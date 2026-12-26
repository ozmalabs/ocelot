"""Contrastive, slot-based constructions for proposition-level commitment.

Qwen examples are stored as attributed graph evidence. A small induction step
aligns the same proposition in a plain assertion and a scoped utterance; the
resulting prefix/suffix template is graph data consumed by the language
adapter. No construction phrase or expected proposition is embedded in the
matcher. Native relation-learning rules still decide whether scoped content
can support semantic acquisition.
"""
from __future__ import annotations

import json
import re
from typing import Any


_ALLOWED_COMMITMENTS = {
    "uncertainty", "denial", "belief", "cessation", "reported_speech",
}
# A single contrastive discourse insertion observed in ordinary dialogue. It
# does not reverse or strengthen the learned commitment; multiword/epistemic
# modifiers still require their own learned semantic effects.
_NEUTRAL_COMMITMENT_INSERTIONS = {"actually"}
_NEGATED_ATTITUDE_AUXILIARIES = (
    ("does", "not"), ("do", "not"), ("did", "not"),
    ("doesn't",), ("don't",), ("didn't",), ("never",),
)
_POSSESSIVE_BINDINGS = {
    "possessive_contraction_subject", "possessive_participant_contraction",
}
_PRONOUN_BINDINGS = {
    "pronoun_inherits_previous_clause_subject",
    "inherit_previous_clause_subject_pronoun",
    "pronoun_refers_to_previous_clause_subject",
}
_INHERITED_REPORT_BINDINGS = {"inherit_previous_clause_subject"} | _PRONOUN_BINDINGS
_PRONOUN_SURFACES = {"he", "she", "they", "it"}


def _surface_tokens(text: str) -> list[str]:
    # Canonicalize typographic apostrophes so Qwen's curly spelling and an
    # ASCII contraction occupy the same learned lexical form.
    normalized = str(text or "").replace("’", "'").replace("‘", "'")
    return [token.casefold() for token in
            re.findall(r"[\w'-]+", normalized, flags=re.UNICODE)]


def _expand_optional_surface(text: str) -> list[str]:
    """Expand ordinary parenthesized optional material in a learned form."""
    match = re.search(r"\(([^()]*)\)", text)
    if not match:
        return [text]
    left, right = text[:match.start()], text[match.end():]
    optional = match.group(1)
    return [left + right, left + optional + right]


def _align_demo(row: dict[str, Any]) -> list[dict[str, Any]]:
    proposition = str(row.get("proposition") or "").strip()
    assertion = str(row.get("assertion") or "").strip()
    wrapped = str(row.get("wrapped") or "").strip()
    if (not proposition
            or _surface_tokens(assertion) != _surface_tokens(proposition)):
        return []
    if wrapped.casefold().count(proposition.casefold()) != 1:
        return []
    start = wrapped.casefold().index(proposition.casefold())
    prefix, suffix = wrapped[:start], wrapped[start + len(proposition):]
    if not _surface_tokens(prefix) or _surface_tokens(prefix) == _surface_tokens(assertion):
        return []
    rows = []
    for expanded in _expand_optional_surface(prefix):
        prefix_tokens = _surface_tokens(expanded)
        source = str(row.get("source") or "speaker").strip()
        semantic_effect = (row.get("semantic_effect")
                           if isinstance(row.get("semantic_effect"), dict) else {})
        binding = str(row.get("source_binding")
                      or semantic_effect.get("source_binding") or "")
        possessive_owner = (
            prefix_tokens[0][:-2] if prefix_tokens
            and prefix_tokens[0].endswith(("'s", "’s")) else "")
        possessive_binding = (
            binding in _POSSESSIVE_BINDINGS
            or semantic_effect.get("holder_binding") in _POSSESSIVE_BINDINGS
            or semantic_effect.get("source_binding") in _POSSESSIVE_BINDINGS)
        pronoun_binding = binding in _PRONOUN_BINDINGS
        source_anchor = (
            "plural_group" if source.casefold() == "we" and prefix_tokens
            and prefix_tokens[0] == "we" else
            "first_person" if "i" in prefix_tokens else
            "participant_slot" if prefix_tokens and source.casefold()
            == prefix_tokens[0] else
            "possessive_participant" if (
                possessive_owner
                and source.casefold() == possessive_owner.casefold()
                and possessive_binding) else
            "inherited_pronoun_participant" if (
                prefix_tokens and prefix_tokens[0] in _PRONOUN_SURFACES
                and pronoun_binding) else
            "inherited_participant" if (
                binding == "inherit_previous_clause_subject") else
            "utterance_source")
        if (binding and source_anchor in {
                "possessive_participant", "inherited_participant",
                "inherited_pronoun_participant"}
                and semantic_effect.get("source_binding") != binding):
            semantic_effect = {**semantic_effect, "source_binding": binding}
        rows.append({
            "construction_key": str(row.get("construction") or "").strip(),
            "prefix_tokens": prefix_tokens,
            "suffix_tokens": _surface_tokens(suffix),
            "proposition": proposition,
            "commitment": str(row.get("commitment") or "").strip().casefold(),
            "commitment_source": source,
            "commitment_source_anchor": source_anchor,
            "wrapped": wrapped,
            "explanation": str(row.get("explanation") or "").strip(),
            "semantic_effect": semantic_effect,
            "experience_message_ids": [
                int(value) for value in (row.get("experience_message_ids") or [])
                if str(value).isdigit()],
        })
    for row in rows:
        if row["commitment"] == "uncertain":
            # Map the teacher's descriptive label into the existing neutral
            # acquisition taxonomy consumed by relation-learning rules.
            row["commitment"] = "uncertainty"
    return [row for row in rows if row["construction_key"]
            and row["commitment"] in _ALLOWED_COMMITMENTS]


def _induction_prefix(row: dict[str, Any]) -> tuple[str, ...]:
    """Normalize an explicitly anchored participant name to one learnable slot."""
    prefix = tuple(row["prefix_tokens"])
    anchor = row.get("commitment_source_anchor")
    if (anchor == "participant_slot"
            and prefix and prefix[0] == str(row.get("commitment_source") or "").casefold()):
        return ("<participant>", *prefix[1:])
    if anchor == "possessive_participant" and prefix:
        return ("<possessive_participant>", *prefix[1:])
    if (anchor == "inherited_pronoun_participant" and prefix
            and prefix[0] in _PRONOUN_SURFACES):
        return ("<pronoun>", *prefix[1:])
    return prefix


def _precedes_within_nonclausal_phrase(tokens: list[str]) -> bool:
    """Allow a participant slot after modifiers/nouns, but not after a verb."""
    try:
        from domains.wordnet_membership import lemmas
        determiners = {"a", "an", "the", "my", "your", "his", "her",
                       "its", "our", "their"}
        for index, token in enumerate(tokens):
            verb = bool(lemmas(token, "v"))
            nominal_after_determiner = (
                index > 0 and tokens[index - 1] in determiners
                and bool(lemmas(token, "n")))
            if verb and not nominal_after_determiner:
                return False
        return True
    except Exception:
        # Without a lexical boundary check, do not search through prior text
        # that may contain a separate clause or reported-speech operator.
        return False


def acquire_contrastive_demonstrations(agent, demonstrations: list[dict[str, Any]],
                                       *, source: str = "Qwen",
                                       source_call_id: str = "",
                                       discourse_modifiers: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Induce reusable scope templates from at least two distinct propositions.

    This is an isolated opt-in learner operation. The authored language layer
    contributes only proposition alignment; retained forms and their source
    examples live in the agent graph and survive save/reload.
    """
    aligned = []
    for row in demonstrations:
        if not isinstance(row, dict):
            continue
        aligned.extend(_align_demo(row))
    by_form: dict[tuple, list[dict[str, Any]]] = {}
    for row in aligned:
        effect_json = json.dumps(row["semantic_effect"], sort_keys=True)
        source_key = ("<participant>"
                      if row.get("commitment_source_anchor") in {
                          "participant_slot", "inherited_participant",
                          "possessive_participant",
                          "inherited_pronoun_participant"}
                      else row["commitment_source"])
        key = (row["construction_key"], _induction_prefix(row),
               tuple(row["suffix_tokens"]), row["commitment"],
               source_key, effect_json)
        by_form.setdefault(key, []).append(row)

    adopted = []
    demo_nodes = []
    for row in aligned:
        node = agent.s.add_node("PropositionConstructionDemonstration", {
            "schema": "proposition_construction_demonstration.v1",
            "construction_key": row["construction_key"],
            "prefix_tokens_json": json.dumps(row["prefix_tokens"]),
            "suffix_tokens_json": json.dumps(row["suffix_tokens"]),
            "proposition": row["proposition"],
            "commitment": row["commitment"],
            "commitment_source": row["commitment_source"],
            "commitment_source_anchor": row["commitment_source_anchor"],
            "wrapped_utterance": row["wrapped"],
            "explanation": row["explanation"],
            "semantic_effect_json": json.dumps(
                row["semantic_effect"], sort_keys=True),
            "experience_message_ids_json": json.dumps(
                row["experience_message_ids"]),
            "teacher_source": source,
            "source_call_id": source_call_id,
            "status": "contrastive_evidence",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_proposition_construction_demonstration", node)
        experience_ids = set(row["experience_message_ids"])
        if experience_ids:
            for message in agent.s.nodes("Message"):
                if int(message.value) in experience_ids:
                    agent.inner.add_edge_unchecked(
                        node, "grounded_in_ordinary_dialogue_message", message)
        demo_nodes.append(node)

    for key, rows in by_form.items():
        (construction_key, prefix_key, suffix, commitment, commitment_source,
         effect_json) = key
        distinct_props = {row["proposition"].casefold() for row in rows}
        if len(distinct_props) < 2:
            continue
        prefix = tuple(rows[0]["prefix_tokens"])
        already = [node for node in agent.s.nodes(
            "LearnedPropositionCommitmentConstruction")
            if agent.s.node(node)["attrs"].get("construction_key") == construction_key
            and _induction_prefix({**rows[0], "prefix_tokens": json.loads(
                agent.s.node(node)["attrs"].get("prefix_tokens_json") or "[]")})
            == prefix_key
            and agent.s.node(node)["attrs"].get("commitment") == commitment
            and (agent.s.node(node)["attrs"].get("semantic_effect_json")
                 or "{}") == effect_json]
        if already:
            continue
        construction = agent.s.add_node(
            "LearnedPropositionCommitmentConstruction", {
                "schema": "learned_proposition_commitment_construction.v1",
                "construction_key": construction_key,
                "family": "outer_proposition_scope",
                "prefix_tokens_json": json.dumps(list(prefix)),
                "suffix_tokens_json": json.dumps(list(suffix)),
                "commitment": commitment,
                "commitment_source": rows[0]["commitment_source"],
                "commitment_source_anchor": rows[0]["commitment_source_anchor"],
                "semantic_effect_json": effect_json,
                "supporting_proposition_count": len(distinct_props),
                "teacher_source": source,
                "source_call_id": source_call_id,
                "status": "retained",
                "confidence": 0.7,
            })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_learned_proposition_commitment_construction",
            construction)
        for node in demo_nodes:
            attrs = agent.s.node(node)["attrs"]
            demo_form = {
                "prefix_tokens": json.loads(attrs.get("prefix_tokens_json") or "[]"),
                "commitment_source_anchor": attrs.get("commitment_source_anchor"),
                "commitment_source": attrs.get("commitment_source"),
            }
            if (attrs.get("construction_key") == construction_key
                    and attrs.get("commitment") == commitment
                    and _induction_prefix(demo_form) == prefix_key
                    and attrs.get("suffix_tokens_json") == json.dumps(list(suffix))
                    and (attrs.get("semantic_effect_json") or "{}") == effect_json):
                agent.inner.add_edge_unchecked(
                    construction, "supported_by_contrastive_demonstration", node)
        adopted.append(construction)
    modifier_nodes = []
    for modifier in discourse_modifiers or []:
        surface = str(modifier.get("surface") or "").strip()
        tokens = _surface_tokens(surface)
        if not tokens or modifier.get("scope") != "outside_core_commitment":
            continue
        node = agent.s.add_node("LearnedPropositionDiscourseModifier", {
            "schema": "learned_proposition_discourse_modifier.v1",
            "tokens_json": json.dumps(tokens),
            "surface": surface,
            "commitment_effect": str(modifier.get("effect") or "none"),
            "semantic_effect_json": json.dumps(
                modifier.get("semantic_effect") or {}, sort_keys=True),
            "teacher_source": source,
            "source_call_id": source_call_id,
            "supporting_example_count": int(modifier.get("supporting_example_count") or 0),
            "status": "retained",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_learned_proposition_discourse_modifier", node)
        modifier_nodes.append(node)
    return {
        "demonstrations": len(demo_nodes),
        "retained_forms": len(adopted),
        "retained_modifiers": len(modifier_nodes),
        "forms": [agent.s.node(node)["attrs"] for node in adopted],
        "modifiers": [agent.s.node(node)["attrs"] for node in modifier_nodes],
    }


def match_learned_commitment(agent, text: str, *,
                             inherited_reporter: str = "") -> dict[str, Any] | None:
    """Read one most-specific retained scope template from graph evidence."""
    tokens = _surface_tokens(text)
    # A teacher may identify a subject-omitted report continuation as inheriting
    # the preceding clause's explicit participant. It is usable only when the
    # caller supplies that discourse antecedent; a bare operator cannot invent
    # its source.
    inherited_matches = []
    if inherited_reporter:
        for node in agent.s.nodes("LearnedPropositionCommitmentConstruction"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            effect = json.loads(attrs.get("semantic_effect_json") or "{}")
            anchor = attrs.get("commitment_source_anchor")
            if (attrs.get("status") != "retained"
                    or attrs.get("commitment") != "reported_speech"
                    or anchor not in {"inherited_participant",
                                      "inherited_pronoun_participant"}
                    or effect.get("source_binding")
                    not in _INHERITED_REPORT_BINDINGS):
                continue
            try:
                prefix = json.loads(attrs.get("prefix_tokens_json") or "[]")
                suffix = json.loads(attrs.get("suffix_tokens_json") or "[]")
            except (TypeError, json.JSONDecodeError):
                continue
            matched_prefix = None
            if (anchor == "inherited_pronoun_participant" and prefix
                    and prefix[0] in _PRONOUN_SURFACES):
                if (len(tokens) > len(prefix) + len(suffix)
                        and tokens[0] in _PRONOUN_SURFACES
                        and tokens[1:len(prefix)] == prefix[1:]
                        and (not suffix or tokens[-len(suffix):] == suffix)):
                    matched_prefix = [tokens[0], *prefix[1:]]
            elif (prefix and len(tokens) > len(prefix) + len(suffix)
                    and tokens[:len(prefix)] == prefix
                    and (not suffix or tokens[-len(suffix):] == suffix)):
                matched_prefix = list(prefix)
            if matched_prefix is not None:
                inherited_matches.append((len(prefix) + len(suffix), node,
                                          attrs, matched_prefix, suffix,
                                          effect, anchor))
    if inherited_matches:
        _, node, attrs, prefix, suffix, effect, anchor = max(
            inherited_matches, key=lambda row: row[0])
        return {
            "node_id": int(node.value),
            "construction_key": attrs.get("construction_key"),
            "commitment": attrs.get("commitment"),
            "commitment_source": inherited_reporter,
            "semantic_effect": effect,
            "teacher_source": attrs.get("teacher_source"),
            "source_call_id": attrs.get("source_call_id"),
            "matched_prefix_tokens": prefix,
            "matched_suffix_tokens": suffix,
            "matched_prefix_start": 0,
            "matched_modifier_tokens": [],
            "matched_modifiers": [],
            "commitment_source_anchor": anchor,
        }
    modifiers = []
    remaining = list(tokens)
    while True:
        candidates = []
        for node in agent.s.nodes("LearnedPropositionDiscourseModifier"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            if attrs.get("status") != "retained":
                continue
            try:
                modifier_tokens = json.loads(attrs.get("tokens_json") or "[]")
            except (TypeError, json.JSONDecodeError):
                continue
            if modifier_tokens and remaining[:len(modifier_tokens)] == modifier_tokens:
                candidates.append((len(modifier_tokens), node, attrs))
        if not candidates:
            break
        count, node, attrs = max(candidates, key=lambda row: row[0])
        modifiers.append({"node_id": int(node.value),
                          "tokens": remaining[:count],
                              "surface": attrs.get("surface"),
                              "semantic_effect": json.loads(
                                  attrs.get("semantic_effect_json") or "{}")})
        remaining = remaining[count:]
    matches = []
    participant_matches = []
    for node in agent.s.nodes("LearnedPropositionCommitmentConstruction"):
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        if attrs.get("status") != "retained":
            continue
        try:
            prefix = json.loads(attrs.get("prefix_tokens_json") or "[]")
            suffix = json.loads(attrs.get("suffix_tokens_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        if len(remaining) <= len(prefix) + len(suffix):
            continue
        if remaining[:len(prefix)] != prefix:
            # Contrastive examples with a first-person subject teach the
            # operator after that subject.  Rebind that single subject slot
            # to a new discourse participant, allowing only regular third
            # person singular inflection on the final operator token.  The
            # complement remains a variable span, as in the exact matcher.
            # This rule is induced from retained examples; it does not name
            # any particular operator, participant, or proposition.
            slot_anchor = attrs.get("commitment_source_anchor")
            subject_slot = (prefix[0] in {"i", "we", "you", "they"}
                            or slot_anchor in {"participant_slot", "plural_group",
                                               "possessive_participant"})
            if (len(prefix) >= 2 and subject_slot and not suffix
                    and len(remaining) >= len(prefix)):
                complement = prefix[-1] if prefix[-1] in {"that", "whether"} else ""
                operator = prefix[1:-1] if complement else prefix[1:]
                original_tokens = re.findall(
                    r"[\w'-]+", str(text or ""), flags=re.UNICODE)
                remaining_offset = len(tokens) - len(remaining)
                search_end = len(remaining) - len(prefix) + 1
                search_offsets = (range(search_end)
                                  if slot_anchor == "participant_slot" else range(1))
                for subject_offset in search_offsets:
                    subject_index = remaining_offset + subject_offset
                    subject_surface = (original_tokens[subject_index]
                                       if subject_index < len(original_tokens)
                                       else remaining[subject_offset])
                    subject_token = remaining[subject_offset]
                    possessive_owner = ""
                    if slot_anchor == "possessive_participant":
                        raw_subject = str(subject_surface)
                        if not raw_subject.endswith(("'s", "’s")):
                            continue
                        possessive_owner = raw_subject[:-2]
                        if (not possessive_owner[:1].isupper()
                                or possessive_owner.casefold() in {
                                    "i", "we", "you", "they", "he", "she",
                                    "it"}):
                            continue
                    # Participant slots can be rebound to a new proper name
                    # wherever the learned operator occurs after a short
                    # introductory phrase, such as "my partner Jordan thinks".
                    if (slot_anchor == "participant_slot"
                            and (not subject_surface[:1].isupper()
                                 or subject_surface.casefold() in {
                                     "i", "we", "you", "they", "he", "she"})):
                        continue
                    if (subject_offset > 0
                            and not _precedes_within_nonclausal_phrase(
                                remaining[:subject_offset])):
                        continue
                    if slot_anchor == "plural_group" and remaining[subject_offset] not in {
                            "we", "they", "you"}:
                        continue
                    operator_offset = subject_offset + 1
                    if (operator_offset < len(remaining)
                            and remaining[operator_offset]
                            in _NEUTRAL_COMMITMENT_INSERTIONS):
                        operator_offset += 1
                    negation_tokens = []
                    for candidate in _NEGATED_ATTITUDE_AUXILIARIES:
                        if remaining[operator_offset:operator_offset + len(candidate)] == list(candidate):
                            negation_tokens = list(candidate)
                            operator_offset += len(candidate)
                            break
                    observed = remaining[operator_offset:
                                         operator_offset + len(operator)]
                    observed_complement = (
                        remaining[operator_offset + len(operator)]
                        if complement and len(remaining) > operator_offset + len(operator)
                        else "")
                    operator_matches = observed == operator
                    # Third-person singular adds a regular -s to the final verb
                    # in the learned operator, while complementizers remain in
                    # their learned position ("I doubt that" -> "Tomas doubts that").
                    if (not operator_matches and operator and len(operator[-1]) > 2
                            and not operator[-1].endswith("s")
                            and observed[:-1] == operator[:-1]
                            and observed[-1:] == [operator[-1] + "s"]):
                        operator_matches = True
                    if (not operator_matches and operator and operator[-1].endswith("y")
                            and observed[:-1] == operator[:-1]
                            and observed[-1:] == [operator[-1][:-1] + "ies"]):
                        operator_matches = True
                    # Do-support leaves the lexical verb uninflected ("does
                    # not think"), while a retained third-person example may
                    # contain the inflected operator ("Nadia thinks").
                    if (not operator_matches and negation_tokens and operator
                            and operator[-1].endswith("s")
                            and observed[:-1] == operator[:-1]
                            and observed[-1:] == [operator[-1][:-1]]):
                        operator_matches = True
                    uses_complement = bool(
                        complement and observed_complement in {"that", "whether"})
                    if operator_matches:
                        consumed = operator_offset + len(operator) + uses_complement
                        matched_prefix = []
                        if (operator_offset > subject_offset + 1
                                and remaining[operator_offset - 1]
                                in _NEUTRAL_COMMITMENT_INSERTIONS):
                            matched_prefix.append(remaining[operator_offset - 1])
                        matched_prefix.extend(negation_tokens)
                        matched_prefix.extend(remaining[
                            operator_offset:operator_offset + len(operator)])
                        if uses_complement:
                            matched_prefix.append(observed_complement)
                        participant_matches.append((
                            consumed, node, attrs, subject_surface,
                            matched_prefix, list(suffix), subject_offset,
                            "negated" if negation_tokens else "affirmed",
                            slot_anchor, subject_token, possessive_owner))
            continue
        if suffix and remaining[-len(suffix):] != suffix:
            continue
        matches.append((len(prefix) + len(suffix), node, attrs))
    if not matches:
        if not participant_matches:
            return None
        (_, node, attrs, subject, matched_prefix, matched_suffix, start_offset,
         polarity, slot_anchor, subject_token, possessive_owner) = max(
            participant_matches, key=lambda row: row[0])
        possessive_slot = slot_anchor == "possessive_participant"
        if possessive_slot:
            subject_anchor = "possessive_participant"
            source_name = possessive_owner
            prefix_tokens = [subject_token.casefold(), *matched_prefix]
        else:
            subject_anchor = ("plural_group" if subject.casefold() == "we"
                              else "participant_slot")
            source_name = subject
            prefix_tokens = [subject.casefold(), *matched_prefix]
        return {
            "node_id": int(node.value),
            "construction_key": attrs.get("construction_key"),
            "commitment": attrs.get("commitment"),
            "commitment_source": source_name,
            "semantic_effect": json.loads(
                attrs.get("semantic_effect_json") or "{}"),
            "teacher_source": attrs.get("teacher_source"),
            "source_call_id": attrs.get("source_call_id"),
            "matched_prefix_tokens": prefix_tokens,
            "matched_suffix_tokens": matched_suffix,
            "matched_prefix_start": len(tokens) - len(remaining) + start_offset,
            "matched_modifier_tokens": [token for modifier in modifiers
                                        for token in modifier["tokens"]],
            "matched_modifiers": modifiers,
            "commitment_source_anchor": subject_anchor,
            "matched_subject": source_name,
            "matched_polarity": polarity,
        }
    _, node, attrs = max(matches, key=lambda row: row[0])
    return {
        "node_id": int(node.value),
        "construction_key": attrs.get("construction_key"),
        "commitment": attrs.get("commitment"),
        "commitment_source": attrs.get("commitment_source"),
        "semantic_effect": json.loads(
            attrs.get("semantic_effect_json") or "{}"),
        "teacher_source": attrs.get("teacher_source"),
        "source_call_id": attrs.get("source_call_id"),
        "matched_prefix_tokens": json.loads(attrs.get("prefix_tokens_json") or "[]"),
        "matched_suffix_tokens": json.loads(attrs.get("suffix_tokens_json") or "[]"),
        "matched_modifier_tokens": [token for modifier in modifiers
                                    for token in modifier["tokens"]],
        "matched_modifiers": modifiers,
        "commitment_source_anchor": attrs.get("commitment_source_anchor", "speaker"),
    }


def record_construction_prediction(agent, *, utterance: str,
                                   commitment: str, source: str = "Jabberwock"):
    """Retain a learner prediction as revisable evidence, not as a rule."""
    node = agent.s.add_node("PropositionConstructionPrediction", {
        "schema": "proposition_construction_prediction.v1",
        "utterance": str(utterance),
        "predicted_commitment": str(commitment),
        "predictor": str(source),
        "status": "awaiting_teacher_review",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_proposition_construction_prediction", node)
    return node


def apply_construction_correction(agent, prediction, demonstrations: list[dict[str, Any]],
                                  *, corrected_commitment: str,
                                  source: str = "Qwen",
                                  source_call_id: str = "",
                                  teacher_reply: str = "") -> dict[str, Any]:
    """Revise a prediction only from two distinct aligned corrective examples.

    Corrections stay in the graph as provenance. The new construction is still
    represented by learned templates and ordinary matched evidence, while the
    earlier prediction remains visible as corrected history.
    """
    corrected_commitment = str(corrected_commitment).casefold()
    aligned = [row for demo in demonstrations if isinstance(demo, dict)
               for row in _align_demo(demo)]
    relevant = [row for row in aligned
                if row["commitment"] == corrected_commitment]
    grouped: dict[tuple, set[str]] = {}
    for row in relevant:
        key = (row["construction_key"], _induction_prefix(row),
               tuple(row["suffix_tokens"]), row["commitment"])
        grouped.setdefault(key, set()).add(row["proposition"].casefold())
    if not grouped or max(map(len, grouped.values())) < 2:
        raise ValueError("correction needs two distinct aligned propositions")

    result = acquire_contrastive_demonstrations(
        agent, demonstrations, source=source, source_call_id=source_call_id)
    agent.s.set_attr(prediction, "status", "corrected")
    agent.s.set_attr(prediction, "corrected_commitment", corrected_commitment)
    correction = agent.s.add_node("PropositionConstructionCorrection", {
        "schema": "proposition_construction_correction.v1",
        "source": source,
        "source_call_id": source_call_id,
        "teacher_reply": str(teacher_reply),
        "previous_prediction": agent.s.node(prediction)["attrs"].get(
            "predicted_commitment"),
        "corrected_commitment": corrected_commitment,
        "supporting_proposition_count": max(map(len, grouped.values())),
        "status": "consolidated",
    })
    agent.inner.add_edge_unchecked(
        prediction, "revised_by_construction_correction", correction)
    agent.inner.add_edge_unchecked(
        agent.agent, "has_proposition_construction_correction", correction)
    corrected_forms = {(key[0], key[1], key[2]) for key in grouped}
    for construction in agent.s.nodes("LearnedPropositionCommitmentConstruction"):
        attrs = agent.s.node(construction)["attrs"]
        try:
            form = (attrs.get("construction_key"),
                    tuple(json.loads(attrs.get("prefix_tokens_json") or "[]")),
                    tuple(json.loads(attrs.get("suffix_tokens_json") or "[]")))
        except (TypeError, json.JSONDecodeError):
            continue
        normalized_form = (form[0], _induction_prefix({
            "prefix_tokens": list(form[1]),
            "commitment_source_anchor": attrs.get("commitment_source_anchor"),
            "commitment_source": attrs.get("commitment_source"),
        }), form[2])
        if normalized_form not in corrected_forms or attrs.get("status") != "retained":
            continue
        if attrs.get("commitment") != corrected_commitment:
            agent.s.set_attr(construction, "status", "superseded")
            agent.inner.add_edge_unchecked(
                construction, "superseded_by_construction_correction", correction)
        else:
            agent.inner.add_edge_unchecked(
                correction, "establishes_construction", construction)
    return {**result, "correction_node_id": int(correction.value),
            "corrected_prediction_id": int(prediction.value)}


def acquire_quoted_repair_construction(
        agent, demonstrations: list[dict[str, Any]], *,
        source: str = "Qwen", source_call_id: str = "",
        teacher_reply: str = "", prediction=None) -> dict[str, Any]:
    """Adopt a natural quoted self-repair construction from contrastive evidence."""
    pairs = []
    for row in demonstrations or []:
        if not isinstance(row, dict):
            continue
        prior = str(row.get("prior_quote") or "").strip()
        repaired = str(row.get("repair_utterance") or "").strip()
        revised = str(row.get("revised_claim") or "").strip()
        if not prior or not repaired or not revised:
            continue
        if row.get("alignment", "unique_same_speaker_quoted_antecedent") != (
                "unique_same_speaker_quoted_antecedent"):
            continue
        pairs.append((prior, revised, repaired, row))
    if (len({row[0].casefold() for row in pairs}) < 2
            or len({row[1].casefold() for row in pairs}) < 2):
        raise ValueError("quoted repair acquisition needs two distinct repairs")
    demo_nodes = []
    for prior, revised, repaired, row in pairs:
        node = agent.s.add_node("QuotedRepairDemonstration", {
            "schema": "quoted_repair_demonstration.v1",
            "prior_quote": prior,
            "revised_claim": revised,
            "repair_utterance": repaired,
            "alignment": "unique_same_speaker_quoted_antecedent",
            "explanation": str(row.get("explanation") or ""),
            "teacher_source": source,
            "source_call_id": source_call_id,
            "status": "contrastive_evidence",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_quoted_repair_demonstration", node)
        demo_nodes.append(node)
    construction = next(
        (node for node in agent.s.nodes("LearnedQuotedRepairConstruction")
         if agent.s.node(node)["attrs"].get("construction_key")
         == "QUOTED_SAME_SPEAKER_REPAIR"
         and agent.s.node(node)["attrs"].get("status") == "retained"), None)
    if construction is None:
        construction = agent.s.add_node("LearnedQuotedRepairConstruction", {
            "schema": "learned_quoted_repair_construction.v1",
            "construction_key": "QUOTED_SAME_SPEAKER_REPAIR",
            "alignment": "unique_same_speaker_quoted_antecedent",
            "supporting_example_count": len({row[0].casefold() for row in pairs}),
            "teacher_source": source,
            "source_call_id": source_call_id,
            "status": "retained",
            "confidence": 0.7,
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_learned_quoted_repair_construction", construction)
    for node in demo_nodes:
        agent.inner.add_edge_unchecked(
            construction, "supported_by_quoted_repair_demonstration", node)
    correction = agent.s.add_node("PropositionConstructionCorrection", {
        "schema": "proposition_construction_correction.v1",
        "source": source,
        "source_call_id": source_call_id,
        "teacher_reply": str(teacher_reply),
        "previous_prediction": (
            agent.s.node(prediction)["attrs"].get("predicted_commitment")
            if prediction is not None else None),
        "corrected_commitment": "unique_same_speaker_quoted_antecedent",
        "supporting_proposition_count": len({row[0].casefold() for row in pairs}),
        "status": "consolidated",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_proposition_construction_correction", correction)
    agent.inner.add_edge_unchecked(
        correction, "establishes_construction", construction)
    if prediction is not None:
        agent.s.set_attr(prediction, "status", "corrected")
        agent.s.set_attr(
            prediction, "corrected_commitment",
            "unique_same_speaker_quoted_antecedent")
        agent.inner.add_edge_unchecked(
            prediction, "revised_by_construction_correction", correction)
    return {
        "construction_node_id": int(construction.value),
        "demonstrations": len(demo_nodes),
        "retained_forms": 1,
        "correction_node_id": int(correction.value),
        "construction": agent.s.node(construction)["attrs"],
    }
