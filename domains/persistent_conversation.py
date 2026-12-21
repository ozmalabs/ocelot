"""Session-scoped proposition retention and interrogation for dialogue pilots.

This module consumes the existing learned construction frames produced by
``dialogue_relation_learning``. It does not reinterpret unrecognized text or
promote a speaker's claim to world truth. Nested content is retained as linked
Proposition nodes with source-message evidence; questions can retrieve only
what those nodes support.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from domains.proposition_commitment import bridge_proposition_evidence


_CLAUSE_LINK = re.compile(r"\s*(,?\s+)(but|and)\s+", re.I)
_DASH_CLAUSE_LINK = re.compile(r"\s+[—–]\s+")
_TIME_WORDS = {"six", "seven", "eight", "nine", "ten", "noon", "midnight",
               "monday", "tuesday", "wednesday", "thursday", "friday"}
_COMMITMENT_FORMS = {
    "uncertainty": {"doubt", "doubts", "doubted", "uncertain", "uncertainty"},
    "belief": {"believe", "believes", "believed", "belief"},
    "denial": {"deny", "denies", "denied", "denial"},
    "cessation": {"no longer", "stopped", "ceased"},
}


def begin_session(agent, session_id: str) -> Any:
    """Set the active dialogue boundary on an isolated learner graph."""
    key = str(session_id or "").strip()
    if not key:
        raise ValueError("session_id must be nonempty")
    agent.inner.set_attr(agent.agent, "active_persistent_conversation_id", key)
    matches = [n for n in agent.s.nodes("PersistentConversationSession")
               if agent.s.node(n)["attrs"].get("session_id") == key]
    if matches:
        return matches[0]
    session = agent.s.add_node("PersistentConversationSession", {
        "schema": "persistent_conversation_session.v1",
        "session_id": key,
        "status": "active",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_persistent_conversation_session", session)
    return session


def register_trusted_dialogue_source(agent, source_identity, *, authority: str,
                                    scope_terms: list[str],
                                    registry_reference: str) -> Any:
    """Register a source using host-owned trust configuration.

    This function must only receive identity and provenance from an external
    trusted host/configuration path. A participant's self-description in chat
    is not sufficient. The registration supports a qualified recommendation
    from the source's reported data; it does not convert that report into a
    verified world fact.
    """
    if not agent.s.has_node(source_identity):
        raise ValueError("trusted source identity must be an existing graph node")
    if agent.s.node(source_identity).get("type") != "Interlocutor":
        raise ValueError("trusted source identity must be an Interlocutor node")
    normalized_scope = [str(term).strip() for term in scope_terms if str(term).strip()]
    if len(set(term.casefold() for term in normalized_scope)) < 2:
        raise ValueError("trusted source scope needs at least two independent terms")
    if not authority.strip() or not registry_reference.strip():
        raise ValueError("authority and external registry reference are required")
    registration = agent.s.add_node("TrustedDialogueSourceRegistration", {
        "schema": "trusted_dialogue_source_registration.v1",
        "status": "active",
        "authority": authority.strip(),
        "scope_terms_json": json.dumps(normalized_scope, ensure_ascii=False),
        "registry_reference": registry_reference.strip(),
        "trust_configuration_origin": "host_owned_external_registry",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_trusted_dialogue_source_registration", registration)
    agent.inner.add_edge_unchecked(
        registration, "trusts_dialogue_interlocutor", source_identity)
    return registration


def _trusted_source_registration(agent, message, content: str):
    identities = set(agent.inner.neighbours(message, "sent_by"))
    if not identities:
        return None
    content_tokens = re.findall(r"[\w’'-]+", str(content or ""))
    matches = []
    for registration in agent.s.nodes("TrustedDialogueSourceRegistration"):
        attrs = agent.s.node(registration)["attrs"]
        if attrs.get("status") != "active":
            continue
        if not identities.intersection(agent.inner.neighbours(
                registration, "trusts_dialogue_interlocutor")):
            continue
        try:
            scope_terms = json.loads(attrs.get("scope_terms_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        if _semantic_overlap(scope_terms, content_tokens) >= 2:
            matches.append(registration)
    return matches[0] if len(matches) == 1 else None


def record_independent_dialogue_verification(agent, proposition, *, verifier: str,
                                            verified_content: str,
                                            evidence_reference: str,
                                            observed_at: str,
                                            outcome: str = "supports") -> Any:
    """Attach a host-delivered independent observation to a retained claim.

    This is an integration boundary for a separately authenticated evidence
    provider. Conversation text cannot create this receipt. The original
    proposition remains unchanged; the external observation gets a distinct
    node and provenance edge. ``outcome`` records support or refutation without
    rewriting the speaker's proposition.
    """
    if not agent.s.has_node(proposition):
        raise ValueError("verification target must be an existing proposition")
    if agent.s.node(proposition).get("type") != "Proposition":
        raise ValueError("verification target must be a Proposition node")
    attrs = agent.s.node(proposition)["attrs"]
    active_id = str(agent.s.node(agent.agent)["attrs"].get(
        "active_persistent_conversation_id") or "default")
    if attrs.get("session_id") != active_id:
        raise ValueError("verification target must belong to the active dialogue")
    if not all(str(value or "").strip() for value in
               (verifier, verified_content, evidence_reference, observed_at)):
        raise ValueError("verifier, content, evidence reference and observation time are required")
    normalized_outcome = str(outcome).strip().casefold()
    if normalized_outcome not in {"supports", "contradicts"}:
        raise ValueError("outcome must be 'supports' or 'contradicts'")
    original = str(attrs.get("content_surface") or _content_for(agent, proposition))
    def topic(value):
        return [token for token in re.findall(r"[\w’'-]+", value.casefold())
                if token not in _TIME_WORDS and not token.isdigit()]
    if _semantic_overlap(topic(original), topic(verified_content)) < 2:
        raise ValueError("independent observation does not match proposition topic")
    receipt = agent.s.add_node("IndependentDialogueVerificationReceipt", {
        "schema": "independent_dialogue_verification_receipt.v1",
        "status": "verified" if normalized_outcome == "supports" else "refuted",
        "outcome": normalized_outcome,
        "verifier": str(verifier).strip(),
        "verified_content": str(verified_content).strip(),
        "evidence_reference": str(evidence_reference).strip(),
        "observed_at": str(observed_at).strip(),
        "origin": "authenticated_external_evidence_provider",
        "dialogue_session_id": active_id,
    })
    agent.inner.add_edge_unchecked(
        proposition, "has_independent_verification_receipt", receipt)
    edge = ("independently_verifies_persistent_proposition"
            if normalized_outcome == "supports"
            else "independently_refutes_persistent_proposition")
    agent.inner.add_edge_unchecked(receipt, edge, proposition)
    agent.inner.add_edge_unchecked(
        agent.agent, "has_independent_dialogue_verification_receipt", receipt)
    return receipt


def active_session(agent):
    attrs = agent.s.node(agent.agent)["attrs"]
    session_id = str(attrs.get("active_persistent_conversation_id") or "default")
    matches = [n for n in agent.s.nodes("PersistentConversationSession")
               if agent.s.node(n)["attrs"].get("session_id") == session_id]
    return matches[0] if matches else begin_session(agent, session_id)


def resolve_explicit_pronoun_system_report(agent, pronoun: str) -> dict | None:
    """Resolve a person pronoun from a retained, source-linked report.

    This consumes only a selected proposition in the active conversation whose
    object is the pronoun system and whose source explicitly states that same
    system. The subject must be the source speaker's first-person self, or a
    named subject in the proposition. One unique candidate is required. The
    result grounds reference within dialogue; it does not verify any other
    proposition or promote the report to world truth.
    """
    target = str(pronoun or "").strip(" .,;:?!'\"“”").casefold()
    system = {
        "he": "he/him", "him": "he/him",
        "she": "she/her", "her": "she/her",
        "they": "they/them", "them": "they/them",
    }.get(target)
    if system is None:
        return None
    session = active_session(agent)
    session_id = str(agent.s.node(session)["attrs"].get("session_id") or "")
    records = []
    first_person = {"i", "me", "my", "we", "us", "our"}
    systems = ("he/him", "she/her", "they/them")

    def stated_systems(content):
        if not re.search(r"\bpronouns?\b", content, re.I):
            return []
        return [candidate for candidate in systems
                if re.search(r"(?<![\w])" + re.escape(candidate.split("/")[0])
                             + r"\s*/\s*" + re.escape(candidate.split("/")[1])
                             + r"(?![\w])", content, re.I)]

    corrections = [node for node in agent.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(node)["attrs"].get("session_id") == session_id
                   and agent.s.node(node)["attrs"].get("status") == "applied"
                   and agent.s.node(node)["attrs"].get("same_speaker") is True]
    for proposition in agent.s.nodes("Proposition"):
        attrs = agent.s.node(proposition)["attrs"]
        if (str(attrs.get("session_id") or "") != session_id
                or str(attrs.get("predicate_surface") or "").casefold()
                not in {"use", "uses"}):
            continue
        content = str(attrs.get("content_surface") or "")
        original_systems = stated_systems(content)
        if not original_systems:
            continue
        arguments = [agent.s.node(argument)["attrs"]
                     for argument in agent.inner.neighbours(
                         proposition, "has_argument")
                     if agent.s.has_node(argument)]
        object_value = next((str(row.get("value") or "") for row in arguments
                             if row.get("role") == "object"), "")
        subject_value = next((str(row.get("value") or "") for row in arguments
                              if row.get("role") == "subject"), "")
        if object_value.casefold() not in {"pronoun", "pronouns"}:
            continue
        source_messages = list(agent.inner.neighbours(
            proposition, "supported_by_source_message"))
        if len(source_messages) != 1 or not agent.s.has_node(source_messages[0]):
            continue
        source_message = source_messages[0]
        source_id = int(source_message.value)
        source_attrs = agent.s.node(source_message)["attrs"]
        if source_attrs.get("from") != "interlocutor":
            continue
        if str(source_attrs.get("text") or "") != content:
            continue
        entity = (str(attrs.get("holder") or "").strip()
                  if subject_value.casefold() in first_person
                  else subject_value.strip())
        if not entity or entity.casefold() in first_person:
            continue
        matching_corrections = [node for node in corrections
                                if int(agent.s.node(node)["attrs"].get(
                                    "target_message_id") or -1) == source_id]
        if matching_corrections:
            # A same-speaker correction supersedes the earlier report for
            # current reference resolution, while both source messages and the
            # correction record remain in the graph for historical questions.
            correction = max(matching_corrections, key=lambda node: int(
                agent.s.node(node)["attrs"].get("source_message_id") or 0))
            correction_attrs = agent.s.node(correction)["attrs"]
            corrected_message = next((message for message in agent.s.nodes("Message")
                                      if int(message.value) == int(
                                          correction_attrs.get("source_message_id") or -1)),
                                     None)
            if corrected_message is None:
                continue
            target_speakers = set(agent.inner.neighbours(source_message, "sent_by"))
            correction_speakers = set(agent.inner.neighbours(
                corrected_message, "sent_by"))
            if not target_speakers or not target_speakers.intersection(
                    correction_speakers):
                continue
            corrected_text = str(correction_attrs.get("corrected_proposition") or "")
            corrected_systems = stated_systems(corrected_text)
            correction_records = [{
                "referent": entity,
                "pronoun_system": corrected_system,
                "proposition_id": int(proposition.value),
                "source_message_id": int(corrected_message.value),
                "correction_id": int(correction.value),
                "correction_source_message_id": int(corrected_message.value),
                "session_id": session_id,
                "evidence_path": "PropositionCommitmentCorrection -> corrects_message -> "
                                 "source-linked pronoun report",
                "epistemic_status": str(attrs.get("epistemic_status") or ""),
            } for corrected_system in corrected_systems]
            records.extend(correction_records)
            continue
        for original_system in original_systems:
            records.append({
                "referent": entity,
                "pronoun_system": original_system,
                "proposition_id": int(proposition.value),
                "source_message_id": source_id,
                "session_id": session_id,
                "evidence_path": "PersistentProposition -> has_argument(subject) -> "
                                 "has_argument(object=pronouns) -> "
                                 "supported_by_source_message",
                "epistemic_status": str(attrs.get("epistemic_status") or ""),
            })
    by_entity = {}
    for record in records:
        by_entity.setdefault(record["referent"].casefold(), []).append(record)
    matches = []
    for entity_records in by_entity.values():
        current_systems = {record["pronoun_system"] for record in entity_records}
        if current_systems != {system}:
            continue
        matches.append(max(entity_records, key=lambda record: int(
            record.get("source_message_id") or 0)))
    return matches[0] if len(matches) == 1 else None


def bind_explicit_pronoun_system_action_target(agent, comp) -> dict | None:
    """Bind one supported action target on a mutable selected comprehension."""
    dispatch = getattr(comp, "dispatch", None) or {}
    evidence = dict(dispatch.get("language_evidence") or {})
    if not evidence.get("anaphoric_reference"):
        return None
    pronoun = str(evidence.get("action_target") or "")
    result = resolve_explicit_pronoun_system_report(agent, pronoun)
    if result is None:
        return None
    target = result["referent"]
    evidence.update({
        "action_target_pronoun": pronoun,
        "action_target": target,
        "action_target_surface": target,
        "action_target_head": target,
        "referent_status": "supported",
        "resolved_reference_status": "supported",
        "resolved_reference_evidence": result["evidence_path"],
        "resolved_reference_target": target,
        "resolved_reference_proposition_id": result["proposition_id"],
        "resolved_reference_source_message_id": result["source_message_id"],
    })
    if result.get("correction_id") is not None:
        evidence.update({
            "resolved_reference_correction_id": result["correction_id"],
            "resolved_reference_correction_source_message_id": result[
                "correction_source_message_id"],
        })
    dispatch = dict(dispatch)
    dispatch["language_evidence"] = evidence
    if str(dispatch.get("object") or "").strip().casefold() == pronoun.casefold():
        dispatch["object"] = target
    comp.dispatch = dispatch
    if str(getattr(comp, "intent", "") or "").startswith("do:"):
        predicate = str(dispatch.get("predicate") or "action")
        comp.intent = f"do:{predicate}({target})"
    return result


def _inherited_clause_source(agent, clause: str) -> str:
    if agent is None:
        return ""
    try:
        from domains.dialogue_relation_learning import classify_relation_claim
        parsed = classify_relation_claim(clause, agent=agent)
    except (ImportError, AttributeError, TypeError):
        return ""
    frames = parsed.get("commitment_frames") or []
    for frame in reversed(frames):
        if frame.get("kind") in {"learned_commitment", "reported_speech"}:
            source = str(frame.get("source") or "").strip()
            if source.casefold() not in {"", "speaker", "i", "we", "you", "they"}:
                return source
    return ""


def _learned_inherited_report(agent, left: str, right: str) -> bool:
    if agent is None:
        return False
    source = _inherited_clause_source(agent, left)
    if not source:
        return False
    try:
        from domains.proposition_commitment_constructions import (
            match_learned_commitment,
        )
        matched = match_learned_commitment(
            agent, right, inherited_reporter=source)
        return bool(matched and matched.get("commitment") == "reported_speech")
    except (ImportError, AttributeError, TypeError):
        return False


def _has_clause_predicate(text: str) -> bool:
    if re.search(r"\b(?:is|are|was|were|has|have|had|believe\w*|doubt\w*|"
                 r"deny\w*|said|says|reported|leaves|left|moved|arrived|stopped)\b",
                 text, re.I):
        return True
    try:
        from domains.wordnet_membership import lemmas
        return any(lemmas(token, "v")
                   for token in re.findall(r"[\w'-]+", text, re.UNICODE))
    except Exception:
        return False


_INHERITED_SOURCE_BINDINGS = {
    "inherit_previous_clause_subject",
    "pronoun_inherits_previous_clause_subject",
    "inherit_previous_clause_subject_pronoun",
    "pronoun_refers_to_previous_clause_subject",
}


def _split_clauses(text: str, agent=None) -> list[tuple[str, str]]:
    """Split finite coordinated clauses while preserving their relation."""
    raw = str(text or "").strip()
    matches = [(match, match.group(2).casefold())
               for match in _CLAUSE_LINK.finditer(raw)]
    if agent is not None:
        matches.extend((match, "dash")
                       for match in _DASH_CLAUSE_LINK.finditer(raw))
    matches.sort(key=lambda row: row[0].start())
    if not matches:
        return [(raw, "")]
    rows = []
    start = 0
    connector = ""
    for match, match_connector in matches:
        left = raw[start:match.start()].strip(" ,;—–")
        right = raw[match.end():].strip()
        # Do not split a discourse marker that does not have finite clause
        # material on both sides. The following subject/verb evidence is
        # required before creating two retained propositions.
        if not left or not right or not _has_clause_predicate(left):
            continue
        right_has_explicit_subject = bool(re.match(
            r"(?:[A-Z][\w'-]*|I|we|he|she|they|it)\s+\w+\b", right))
        if not right_has_explicit_subject and not _learned_inherited_report(
                agent, left, right):
            continue
        rows.append((left, connector))
        start = match.end()
        connector = match_connector
    rows.append((raw[start:].strip(" ,;"), connector))
    return [(clause, link) for clause, link in rows if clause]


def _source_event(agent, message):
    message_id = int(message.value)
    return next((event for event in agent.s.nodes("EpisodicEvent")
                 if agent.s.node(event)["attrs"].get("source_message_id") == message_id), None)


def _selected_relation_and_frame(agent, message):
    """Read the selected relation or compose one simple frame from typed gaps."""
    interpretation_id = agent.s.node(message)["attrs"].get(
        "communication_interpretation_id")
    if interpretation_id is None or not agent.s.has_node(interpretation_id):
        return {}, {}
    attrs = agent.s.node(interpretation_id)["attrs"]
    try:
        relation = json.loads(attrs.get("selected_relation_json") or "{}")
        frame = json.loads(attrs.get("selected_frame_json") or "{}")
    except (TypeError, ValueError):
        return {}, {}
    selected_subject = relation.get("subject")
    selected_predicate = relation.get("predicate")
    if (isinstance(selected_subject, dict) and selected_subject.get("role") == "content"
            and selected_subject.get("pos") in {"noun", "pronoun"}
            and isinstance(selected_predicate, dict)
            and selected_predicate.get("role") == "content"
            and selected_predicate.get("pos") == "verb"):
        return relation, frame
    elements = frame.get("elements") if isinstance(frame, dict) else None
    if not isinstance(elements, list):
        return relation, frame
    typed = []
    for original in elements:
        if not isinstance(original, dict):
            continue
        row = dict(original)
        surface = str(row.get("surface") or "").strip(".,;:?!")
        low = surface.casefold()
        role, pos = row.get("role"), row.get("pos")
        previous = typed[-1] if typed else {}
        prev_pos = previous.get("pos")
        if pos == "pronoun" and low in {"i", "we", "he", "she", "they"}:
            # First- and third-person clause subjects remain semantic roles
            # even though the surface grammar labels them function words.
            category = "pronoun"
        elif role in {"function", "focus"}:
            category = pos
        elif pos in {"noun", "verb", "adj", "adv", "pronoun"}:
            category = pos
            if pos == "noun" and prev_pos == "pronoun":
                # In a declarative clause, a WordNet noun/verb homograph after
                # its subject pronoun occupies the predicate slot ("I use ...").
                try:
                    from domains.wordnet_membership import lemmas
                    if lemmas(low, "v"):
                        category = "verb"
                except Exception:
                    pass
        else:
            try:
                from domains.wordnet_membership import lemmas
                has_noun, has_verb, has_adj, has_adv = (
                    bool(lemmas(low, candidate)) for candidate in ("n", "v", "a", "r"))
            except Exception:
                has_noun = has_verb = has_adj = has_adv = False
            if surface[:1].isupper():
                category = "noun"
            elif prev_pos in {"determiner", "preposition", "pronoun"}:
                category = "noun" if has_noun else "verb" if has_verb else None
            elif prev_pos == "noun" and has_verb:
                category = "verb"
            else:
                category = ("noun" if has_noun else "verb" if has_verb else
                            "adj" if has_adj else "adv" if has_adv else None)
        row["role"] = ("content" if category in {
            "noun", "verb", "adj", "adv", "pronoun"} else role)
        row["pos"] = category or pos
        typed.append(row)
    copula_index = next((i for i, row in enumerate(typed)
                         if row.get("role") == "function"
                         and row.get("pos") in {"copula", "auxiliary"}), None)
    start = copula_index + 1 if copula_index is not None else 0
    predicate_index = next((i for i in range(start, len(typed))
                            if typed[i].get("role") == "content"
                            and typed[i].get("pos") == "verb"), None)
    if predicate_index is None:
        return relation, frame
    subject_limit = (copula_index if copula_index is not None
                     and typed[copula_index].get("pos") == "copula"
                     else predicate_index)
    subject_index = next((i for i in range(subject_limit - 1, -1, -1)
                          if typed[i].get("pos") in {"noun", "pronoun"}), None)
    if subject_index is None:
        return relation, frame
    subject, predicate = typed[subject_index], typed[predicate_index]
    first_preposition = next((i for i in range(predicate_index + 1, len(typed))
                              if typed[i].get("role") == "function"
                              and typed[i].get("pos") == "preposition"), len(typed))
    direct_object = next((row for row in typed[predicate_index + 1:first_preposition]
                          if row.get("role") == "content"
                          and row.get("pos") == "noun"), None)
    oblique = None
    for i in range(predicate_index + 1, len(typed)):
        if (typed[i].get("role") == "function"
                and typed[i].get("pos") == "preposition"):
            oblique = next((row for row in typed[i + 1:]
                            if row.get("role") == "content"
                            and row.get("pos") == "noun"), None)
            if oblique:
                break
    relation = {"focus": relation.get("focus") or "polar",
                "predicate": predicate, "subject": subject,
                "object": direct_object,
                "objects": [direct_object] if direct_object else [],
                "oblique": oblique, "obliques": [oblique] if oblique else []}
    return relation, {**frame, "elements": typed}


def _capture_selected_relation(agent, message, event, session, text: str,
                               claim: dict) -> list[Any]:
    """Retain one complete selected language relation as an unverified claim."""
    message_attrs = agent.s.node(message)["attrs"]
    interpretation_id = message_attrs.get("communication_interpretation_id")
    if interpretation_id is None or not agent.s.has_node(interpretation_id):
        return []
    interp = agent.s.node(interpretation_id)["attrs"]
    if (interp.get("parsed_relation_schema") != "communication_relation_projection.v1"
            or interp.get("parsed_relation_status") != "selected_parse_unverified"):
        return []
    relation, frame = _selected_relation_and_frame(agent, message)
    if (not isinstance(relation, dict) or relation.get("embedded_relations")
            or not isinstance(frame, dict) or len(_split_clauses(text)) != 1):
        return []
    # Do not flatten operators whose scope the selected parse has not resolved.
    if re.search(r"\b(?:say|says|said|tell|told|report|reported|hear|heard|"
                 r"think|thinks|believe|believes|doubt|doubts|deny|denies|"
                 r"not|never|maybe|perhaps|might|must|should|could|would)\b",
                 text, re.I):
        return []
    if claim.get("stance") not in {"assertion", "correction"}:
        return []
    if any(row.get("kind") != "assertion"
           for row in (claim.get("commitment_frames") or [])):
        return []
    predicate, subject = relation.get("predicate"), relation.get("subject")
    if (not isinstance(predicate, dict) or predicate.get("pos") != "verb"
            or not isinstance(subject, dict)
            or subject.get("pos") not in {"noun", "pronoun"}):
        return []
    objects = [v for v in relation.get("objects", []) if isinstance(v, dict)]
    obliques = [v for v in relation.get("obliques", []) if isinstance(v, dict)]
    if len(objects) > 1 or len(obliques) > 1:
        return []
    pred = str(predicate.get("surface") or "").strip(".,;:?!").casefold()
    subj = str(subject.get("surface") or "").strip(".,;:?!")
    if not pred or not subj:
        return []
    arguments = {"subject": subj}
    obj, oblique = relation.get("object"), relation.get("oblique")
    if isinstance(obj, dict) and obj.get("surface"):
        arguments["object"] = str(obj["surface"]).strip(".,;:?!")
    elif isinstance(oblique, dict) and oblique.get("surface"):
        value = str(oblique["surface"]).strip(".,;:?!")
        elements = frame.get("elements") or []
        token_index = next((i for i, row in enumerate(elements)
                            if str(row.get("surface") or "").strip(".,;:?!").casefold()
                            == value.casefold()), None)
        governor = (str(elements[token_index - 1].get("surface") or "").casefold()
                    if token_index and isinstance(elements[token_index - 1], dict)
                    else "")
        arguments["time" if governor in {"at", "on", "during", "before", "after"}
                  else "oblique"] = value
    # Preserve additional explicit prepositional roles omitted from the
    # single-clause relation composer (for example, “moved ... after the storm”).
    elements = frame.get("elements") or []
    for index, token in enumerate(elements):
        if not isinstance(token, dict) or not (
                token.get("role") == "function"
                and token.get("pos") == "preposition"):
            continue
        prep = str(token.get("surface") or "").strip(".,;:?!").casefold()
        complement = next((row for row in elements[index + 1:]
                           if isinstance(row, dict)
                           and row.get("role") == "content"
                           and row.get("pos") == "noun"), None)
        if not prep or complement is None:
            continue
        value = str(complement.get("surface") or "").strip(".,;:?!")
        if not value or value.casefold() in {str(v).casefold()
                                             for v in arguments.values()}:
            continue
        role = f"time_{prep}" if prep in {"at", "on", "during", "before", "after"} else f"prep_{prep}"
        if role not in arguments:
            arguments[role] = value
    session_id = str(agent.s.node(session)["attrs"].get("session_id") or "")
    message_id = int(message.value)
    result = bridge_proposition_evidence(agent, {
        "schema": "neutral_proposition_evidence.v1",
        "kind": "explicit_neutral",
        "predicate": pred,
        "arguments": arguments,
        "polarity": "affirmed",
        "provider": "selected_language_relation_projection",
        "evidence_id": f"conversation:{session_id}:{message_id}:selected_relation",
        "confidence": 0.55,
        "commitment_status": "uncommitted",
    }, source_event=event)
    proposition = result.get("proposition") if result.get("supported") else None
    if proposition is None:
        return []
    speaker = str(agent.s.node(event)["attrs"].get("source_speaker") or "speaker")
    for key, value in {
            "session_id": session_id, "source_message_id": message_id,
            "frame_kind": "selected_parse_assertion", "commitment": "assertion",
            "holder": speaker, "predicate_surface": pred, "subject_surface": subj,
            "content_surface": str(text).strip(),
            "epistemic_status": "speaker_asserted_not_verified",
            "parse_status": "selected_parse_unverified",
            "semantic_projection_provider": "selected_language_relation_projection"}.items():
        agent.inner.set_attr(proposition, key, value)
    registration = _trusted_source_registration(agent, message, text)
    if registration is not None and claim.get("stance") == "assertion":
        registration_attrs = agent.s.node(registration)["attrs"]
        for key, value in {
                "epistemic_status": "trusted_source_report_not_verified",
                "source_trust_status": "registered_report",
                "trusted_source_registration_id": int(registration.value),
                "trusted_source_authority": registration_attrs["authority"],
                "trusted_source_registry_reference": registration_attrs[
                    "registry_reference"]}.items():
            agent.inner.set_attr(proposition, key, value)
    agent.inner.add_edge_unchecked(session, "contains_persistent_proposition", proposition)
    agent.inner.add_edge_unchecked(message, "contributes_persistent_proposition", proposition)
    agent.inner.add_edge_unchecked(proposition, "supported_by_source_message", message)
    evidence = result.get("evidence")
    if evidence is not None:
        for key, value in {"session_id": session_id, "source_message_id": message_id,
                           "source_speaker": speaker}.items():
            agent.inner.set_attr(evidence, key, value)
    agent.inner.set_attr(message, "persistent_proposition_capture", "complete")
    agent.inner.set_attr(message, "persistent_proposition_count", 1)
    return [proposition]


def _materialize_frames(agent, message, event, session, frames: list[dict],
                        *, clause_index: int, connector: str,
                        claim: dict, reference_binding: dict | None = None,
                        opaque_embedded_scope: bool = False) -> list[Any]:
    if not frames:
        return []
    session_id = agent.s.node(session)["attrs"]["session_id"]
    message_id = int(message.value)
    created = []
    child = None
    # The frame list is outer-to-inner. Materialize the content first so every
    # attitude/reported-speech frame can point to its child proposition.
    for frame_index in range(len(frames) - 1, -1, -1):
        frame = frames[frame_index]
        kind = str(frame.get("kind") or "assertion")
        commitment = str(frame.get("commitment") or "assertion")
        source = str(frame.get("source") or "speaker")
        if source.casefold() in {"speaker", "i"}:
            source = str(agent.s.node(event)["attrs"].get("source_speaker")
                         or source)
        surface = str(frame.get("surface") or "").strip()
        if kind in {"learned_discourse_modifier", "evidential"}:
            predicate = "evidential:" + str(
                (frame.get("semantic_effect") or {}).get("operator") or surface.casefold())
            args = {"source": source, "content": str(int(child.value)) if child else surface}
        elif kind == "reported_speech" or commitment == "reported":
            predicate = "reported_speech"
            args = {"reporter": source,
                    "content": str(int(child.value)) if child else surface}
        elif kind == "learned_commitment" or commitment in _COMMITMENT_FORMS:
            predicate = "attitude:" + commitment
            args = {"holder": source,
                    "content": str(int(child.value)) if child else surface}
        elif kind == "correction":
            predicate = "correction"
            args = {"holder": source,
                    "content": str(int(child.value)) if child else surface}
        else:
            predicate = "asserted_clause"
            args = {"content": surface}
        evidence_id = f"conversation:{session_id}:{message_id}:{clause_index}:{frame_index}"
        result = bridge_proposition_evidence(agent, {
            "schema": "neutral_proposition_evidence.v1",
            "kind": "explicit_neutral",
            "predicate": predicate,
            "arguments": args,
            "polarity": ("negated" if frame.get("polarity") == "negated"
                         else "affirmed"),
            "provider": "learned_construction_frame_projection",
            "evidence_id": evidence_id,
            "commitment_status": "uncommitted",
        }, source_event=event)
        if not result.get("supported") or result.get("proposition") is None:
            continue
        proposition = result["proposition"]
        attrs = {
            "session_id": session_id,
            "source_message_id": message_id,
            "clause_index": clause_index,
            "frame_index": frame_index,
            "frame_kind": kind,
            "commitment": commitment,
            "polarity": ("negated" if frame.get("polarity") == "negated"
                         else "affirmed"),
            "holder": source,
            "content_surface": surface,
            "coordination": connector,
            "stance": claim.get("stance", "assertion"),
            "epistemic_status": "attributed_not_verified",
            "semantic_effect_json": json.dumps(
                frame.get("semantic_effect") or {}, sort_keys=True),
            "source_binding": str(frame.get("source_binding") or ""),
            "source_resolution": str(frame.get("source_resolution") or ""),
        }
        if opaque_embedded_scope:
            attrs["embedded_scope_status"] = "unresolved_opaque_attributed_content"
            attrs["parse_status"] = "known_outer_attitude_embedded_scope_unresolved"
        if reference_binding and kind == "assertion":
            attrs.update({
                "resolved_anaphor_surface": reference_binding["pronoun"],
                "resolved_reference_surface": reference_binding["antecedent_surface"],
                "reference_resolution_basis": reference_binding["basis"],
            })
        if (len(frames) == 1 and kind == "assertion"
                and commitment == "assertion"
                and claim.get("stance", "assertion") == "assertion"):
            registration = _trusted_source_registration(agent, message, surface)
            if registration is not None:
                registration_attrs = agent.s.node(registration)["attrs"]
                attrs.update({
                    "epistemic_status": "trusted_source_report_not_verified",
                    "source_trust_status": "registered_report",
                    "trusted_source_registration_id": int(registration.value),
                    "trusted_source_authority": registration_attrs["authority"],
                    "trusted_source_registry_reference": registration_attrs[
                        "registry_reference"],
                })
        for key, value in attrs.items():
            agent.inner.set_attr(proposition, key, value)
        agent.inner.add_edge_unchecked(session, "contains_persistent_proposition", proposition)
        agent.inner.add_edge_unchecked(message, "contributes_persistent_proposition", proposition)
        agent.inner.add_edge_unchecked(proposition, "supported_by_source_message", message)
        evidence = result.get("evidence")
        if evidence is not None:
            agent.inner.set_attr(evidence, "session_id", session_id)
            agent.inner.set_attr(evidence, "source_message_id", message_id)
            agent.inner.set_attr(evidence, "source_speaker",
                                 agent.s.node(event)["attrs"].get("source_speaker", ""))
        if reference_binding and kind == "assertion":
            binding_node = agent.s.add_node("PersistentConversationReferenceBinding", {
                "schema": "persistent_conversation_reference_binding.v1",
                "status": "resolved",
                "session_id": session_id,
                "source_message_id": message_id,
                "clause_index": clause_index,
                "pronoun": reference_binding["pronoun"],
                "antecedent_surface": reference_binding["antecedent_surface"],
                "resolution_basis": reference_binding["basis"],
            })
            agent.inner.add_edge_unchecked(
                binding_node, "binds_persistent_proposition", proposition)
            agent.inner.add_edge_unchecked(
                binding_node, "resolves_to_prior_persistent_proposition",
                reference_binding["antecedent_proposition"])
            agent.inner.add_edge_unchecked(
                binding_node, "supported_by_source_message", message)
            agent.inner.add_edge_unchecked(
                session, "contains_persistent_reference_binding", binding_node)
        if child is not None:
            edge = ("reports_content" if predicate == "reported_speech"
                    else "attitude_content" if predicate.startswith("attitude:")
                    else "frames_content")
            agent.inner.add_edge_unchecked(proposition, edge, child)
        created.append(proposition)
        child = proposition
    created.reverse()
    if created:
        agent.inner.set_attr(message, "persistent_proposition_capture", "complete")
        agent.inner.set_attr(message, "persistent_proposition_count", len(created))
    return created


def _resolve_same_turn_it(agent, message, clause: str, clause_index: int,
                          previous_clause: str,
                          previous_propositions: list[Any]):
    """Resolve singular ``it`` only to a unique parsed content subject.

    The selected language parse identifies the event subject (separately from
    an attitude holder and temporal obliques). We bind only when that noun is
    explicitly present in the immediately previous clause and maps to exactly
    one retained assertion proposition from that clause. Otherwise the text
    remains unresolved and no proposition is rewritten.
    """
    pronoun_match = re.search(r"\bit\b(?=\s+\w+)", clause, re.I)
    if not pronoun_match or not previous_clause:
        return clause, None
    relation, _frame = _selected_relation_and_frame(agent, message)
    subject = relation.get("subject") if isinstance(relation, dict) else None
    if not isinstance(subject, dict) or subject.get("pos") != "noun":
        return clause, None
    antecedent = str(subject.get("surface") or "").strip(".,;:?!")
    if (not antecedent or antecedent.casefold() in _TIME_WORDS
            or not re.search(rf"(?<!\w){re.escape(antecedent)}(?!\w)",
                             previous_clause, re.I)):
        return clause, None
    candidates = []
    for proposition in previous_propositions:
        attrs = agent.s.node(proposition)["attrs"]
        if (attrs.get("frame_kind") != "assertion"
                or not re.search(rf"(?<!\w){re.escape(antecedent)}(?!\w)",
                                 _content_for(agent, proposition), re.I)):
            continue
        candidates.append(proposition)
    if len(candidates) != 1:
        return clause, None
    mention = antecedent
    determiner = re.search(
        rf"\b(the|a|an)\s+{re.escape(antecedent)}\b", previous_clause, re.I)
    if determiner:
        mention = f"{determiner.group(1)} {antecedent}"
    resolved = (clause[:pronoun_match.start()] + mention
                + clause[pronoun_match.end():])
    return resolved, {
        "pronoun": pronoun_match.group(0),
        "antecedent_surface": mention,
        "antecedent_proposition": candidates[0],
        "basis": "same_sentence_unique_preceding_event_subject",
    }


def _record_unresolved_scope(agent, message, event, text: str, operator: str,
                             *, within_attributed_content: bool = False):
    """Keep an opaque clause relation visible without asserting either event.

    Until the selected language parse supplies explicit scope links, treating
    a conditional/cause clause as an ordinary assertion can promote a
    subordinate verb (often the condition) to a fact. This record preserves
    the observed utterance and the missing semantic contract without entering
    the persistent proposition answer path.
    """
    message_id = int(message.value)
    session = active_session(agent)
    session_id = str(agent.s.node(session)["attrs"].get("session_id") or "")
    existing = [node for node in agent.s.nodes("PersistentConversationUnresolvedRelation")
                if agent.s.node(node)["attrs"].get("source_message_id") == message_id]
    if existing:
        return existing
    speaker = str(agent.s.node(event)["attrs"].get("source_speaker") or "speaker")
    relation = agent.s.add_node("PersistentConversationUnresolvedRelation", {
        "schema": "persistent_conversation_unresolved_relation.v1",
        "status": "unresolved_scope",
        "scope_operator": operator,
        "surface": str(text).strip(),
        "session_id": session_id,
        "source_message_id": message_id,
        "source_speaker": speaker,
        "reason": "selected_parse_has_no_explicit_clause_scope_binding",
        "within_attributed_content": int(within_attributed_content),
    })
    agent.inner.add_edge_unchecked(session, "contains_unresolved_persistent_relation", relation)
    agent.inner.add_edge_unchecked(message, "has_unresolved_persistent_relation", relation)
    agent.inner.add_edge_unchecked(relation, "supported_by_source_message", message)
    agent.inner.set_attr(
        message, "persistent_proposition_capture",
        "partial_attributed_scope" if within_attributed_content else "unresolved_scope")
    if not within_attributed_content:
        agent.inner.set_attr(message, "persistent_proposition_count", 0)
    return [relation]


def _capture_scoped_relation(agent, message, event, text: str, session,
                             scope_link: dict) -> list[Any]:
    """Materialize a parser-grounded conditional or causal relation.

    Both clause records stay epistemically distinct from verified events. A
    condition is never recorded as an assertion; cause/effect clauses remain
    speaker claims, while their causal link records the speaker's explanation.
    """
    operator = str(scope_link.get("operator") or "")
    slots = (("antecedent", "consequent") if operator == "conditional"
             else ("cause", "effect") if operator == "causal" else ())
    if not slots:
        return []
    session_id = str(agent.s.node(session)["attrs"].get("session_id") or "")
    message_id = int(message.value)
    speaker = str(agent.s.node(event)["attrs"].get("source_speaker") or "speaker")
    claims = []
    for slot in slots:
        relation = scope_link.get(slot)
        if not isinstance(relation, dict):
            return []
        predicate = relation.get("predicate")
        subject = relation.get("subject")
        if (not isinstance(predicate, dict) or predicate.get("pos") != "verb"
                or not isinstance(subject, dict)
                or subject.get("pos") not in {"noun", "pronoun"}):
            return []
        pred = str(predicate.get("surface") or "").strip(".,;:?!")
        subj = str(subject.get("surface") or "").strip(".,;:?!")
        if not pred or not subj:
            return []
        args = {"subject": subj}
        objects = relation.get("objects") or []
        obliques = relation.get("obliques") or []
        if len(objects) > 1 or len(obliques) > 1:
            return []
        if objects and isinstance(objects[0], dict) and objects[0].get("surface"):
            args["object"] = str(objects[0]["surface"]).strip(".,;:?!")
        if obliques and isinstance(obliques[0], dict) and obliques[0].get("surface"):
            args["oblique"] = str(obliques[0]["surface"]).strip(".,;:?!")
        epistemic = ("conditional_not_asserted" if operator == "conditional"
                     else "speaker_asserted_not_verified")
        result = bridge_proposition_evidence(agent, {
            "schema": "neutral_proposition_evidence.v1",
            "kind": "explicit_neutral", "predicate": pred,
            "arguments": args, "polarity": "affirmed",
            "provider": "selected_clause_scope_projection",
            "evidence_id": f"conversation:{session_id}:{message_id}:{operator}:{slot}",
            "commitment_status": "uncommitted",
        }, source_event=event)
        proposition = result.get("proposition") if result.get("supported") else None
        if proposition is None:
            return []
        surface = " ".join(
            str(relation.get(key, {}).get("surface") or "").strip(".,;:?!")
            for key in ("subject", "predicate")).strip()
        attrs = {
            "session_id": session_id, "source_message_id": message_id,
            "frame_kind": f"{operator}_{slot}",
            "commitment": ("conditional" if operator == "conditional" else "assertion"),
            "holder": speaker, "predicate_surface": pred,
            "subject_surface": subj, "content_surface": surface,
            "epistemic_status": epistemic,
            "parse_status": "selected_parse_scope_linked",
        }
        for key, value in attrs.items():
            agent.inner.set_attr(proposition, key, value)
        agent.inner.add_edge_unchecked(session, "contains_persistent_proposition", proposition)
        agent.inner.add_edge_unchecked(message, "contributes_persistent_proposition", proposition)
        agent.inner.add_edge_unchecked(proposition, "supported_by_source_message", message)
        claims.append(proposition)
    relation_node = agent.s.add_node("PersistentConversationClauseRelation", {
        "schema": "persistent_conversation_clause_relation.v1",
        "operator": operator,
        "status": ("conditional_not_verified" if operator == "conditional"
                   else "speaker_causal_explanation_not_verified"),
        "session_id": session_id, "source_message_id": message_id,
        "source_speaker": speaker, "surface": str(text).strip(),
    })
    if operator == "conditional":
        agent.inner.add_edge_unchecked(relation_node, "has_antecedent", claims[0])
        agent.inner.add_edge_unchecked(relation_node, "has_consequent", claims[1])
    else:
        agent.inner.add_edge_unchecked(relation_node, "has_cause", claims[0])
        agent.inner.add_edge_unchecked(relation_node, "has_effect", claims[1])
    agent.inner.add_edge_unchecked(session, "contains_persistent_clause_relation", relation_node)
    agent.inner.add_edge_unchecked(message, "has_persistent_clause_relation", relation_node)
    agent.inner.add_edge_unchecked(relation_node, "supported_by_source_message", message)
    agent.inner.set_attr(message, "persistent_proposition_capture", "complete")
    agent.inner.set_attr(message, "persistent_proposition_count", len(claims))
    return claims


def capture_turn(agent, message, event, text: str, claim: dict) -> list[Any]:
    """Materialize nested, source-linked claims without accepting their truth."""
    if not agent.s.has_node(message) or not agent.s.has_node(event):
        return []
    # Questions, requests and acknowledgements are not evidence that their
    # presuppositions are true. In particular, never turn the wh-word into a
    # participant/holder merely because a construction parser matched it.
    message_attrs = agent.s.node(message)["attrs"]
    if ("?" in str(text or "")
            or message_attrs.get("speech_act") == "question"
            or message_attrs.get("dialogue_act") == "question"):
        return []
    if message_attrs.get("persistent_proposition_capture") in {
            "complete", "unresolved_scope", "partial_attributed_scope"}:
        return list(agent.inner.neighbours(message, "contributes_persistent_proposition"))
    # The current parse may recognize a verb inside a subordinate clause while
    # leaving the relation between clauses unresolved. Do not materialize that
    # verb as an ordinary assertion (for example, `inspected` from an `if`
    # condition) until the parser provides explicit scope links.
    scope_markers = (
        ("conditional", r"\b(?:if|unless|provided that|in case)\b"),
        ("causal", r"\b(?:because|since|therefore|so that)\b"),
        ("concessive", r"\b(?:although|even though|whereas)\b"),
    )
    interpretation_id = message_attrs.get("communication_interpretation_id")
    parsed_relation = {}
    if interpretation_id is not None and agent.s.has_node(interpretation_id):
        attrs = agent.s.node(interpretation_id)["attrs"]
        try:
            parsed_relation = json.loads(attrs.get("selected_relation_json") or "{}")
        except (TypeError, ValueError):
            parsed_relation = {}
    for operator, pattern in scope_markers:
        if not re.search(pattern, str(text or ""), re.I):
            continue
        scope_links = parsed_relation.get("scope_links")
        if isinstance(scope_links, list) and len(scope_links) == 1:
            scoped = _capture_scoped_relation(
                agent, message, event, text, active_session(agent), scope_links[0])
            if scoped:
                return scoped
        # Keep a recognized attitude's unresolved causal content opaque while
        # still capturing a separately coordinated, acquired reported-speech
        # clause. Without this split, an earlier "since" guard swallows a
        # later dash-linked "says" clause before source binding can run.
        clauses = _split_clauses(text, agent=agent)
        if len(clauses) == 2 and clauses[1][1] == "dash":
            from domains.dialogue_relation_learning import classify_relation_claim
            first_text, _ = clauses[0]
            report_text, _ = clauses[1]
            first_claim = classify_relation_claim(first_text, agent=agent)
            reporter = _inherited_clause_source(agent, first_text)
            report_claim = (classify_relation_claim(
                report_text, agent=agent, inherited_reporter=reporter)
                if reporter else {})
            first_frames = first_claim.get("commitment_frames") or []
            first_semantic = [row for row in first_frames
                              if row.get("kind") != "correction"]
            report_frames = report_claim.get("commitment_frames") or []
            inherited_report = next((row for row in report_frames
                                     if row.get("kind") == "reported_speech"
                                     and row.get("source_binding")
                                     in _INHERITED_SOURCE_BINDINGS), None)
            if (reporter and len(first_semantic) == 2
                    and first_semantic[0].get("kind") == "learned_commitment"
                    and first_semantic[0].get("commitment")
                    in {"belief", "uncertainty", "denial"}
                    and str(first_semantic[0].get("source") or "").casefold()
                    == reporter.casefold()
                    and first_semantic[1].get("kind") == "assertion"
                    and inherited_report is not None):
                scope_records = _record_unresolved_scope(
                    agent, message, event, text, operator,
                    within_attributed_content=True)
                created = _materialize_frames(
                    agent, message, event, active_session(agent), first_frames,
                    clause_index=0, connector="", claim=first_claim,
                    opaque_embedded_scope=True)
                outer = next((node for node in created
                              if agent.s.node(node)["attrs"].get("frame_kind")
                              == "learned_commitment"), None)
                if outer is not None and scope_records:
                    agent.inner.add_edge_unchecked(
                        scope_records[0], "scope_of_attributed_proposition", outer)
                report_frames = [
                    ({**frame, "source": reporter}
                     if frame.get("kind") == "reported_speech"
                     and frame.get("source_binding")
                     in _INHERITED_SOURCE_BINDINGS else frame)
                    for frame in report_frames]
                created.extend(_materialize_frames(
                    agent, message, event, active_session(agent), report_frames,
                    clause_index=1, connector="dash", claim=report_claim))
                if created:
                    agent.inner.set_attr(
                        message, "persistent_proposition_capture",
                        "partial_attributed_scope")
                    agent.inner.set_attr(
                        message, "persistent_proposition_count", len(created))
                    return created
        # Keep a recognized acquired attitude and its source even if an
        # embedded condition/cause has no parse binding. Its child remains
        # opaque attributed content; this path does not derive either event
        # or materialize a causal/conditional edge.
        frames = claim.get("commitment_frames") or []
        semantic_frames = [row for row in frames
                           if row.get("kind") != "correction"]
        if (len(semantic_frames) == 2
                and semantic_frames[0].get("kind") == "learned_commitment"
                and semantic_frames[0].get("commitment") in {
                    "belief", "uncertainty", "denial"}
                and str(semantic_frames[0].get("source") or "").casefold()
                not in {"", "speaker", "i", "we", "you", "they"}
                and semantic_frames[1].get("kind") == "assertion"):
            scope_records = _record_unresolved_scope(
                agent, message, event, text, operator,
                within_attributed_content=True)
            created = _materialize_frames(
                agent, message, event, active_session(agent), frames,
                clause_index=0, connector="", claim=claim,
                opaque_embedded_scope=True)
            if created:
                outer = next((node for node in created
                              if agent.s.node(node)["attrs"].get("frame_kind")
                              == "learned_commitment"), None)
                if outer is not None and scope_records:
                    agent.inner.add_edge_unchecked(
                        scope_records[0], "scope_of_attributed_proposition", outer)
                agent.inner.set_attr(
                    message, "persistent_proposition_capture", "partial_attributed_scope")
                agent.inner.set_attr(message, "persistent_proposition_count",
                                     len(created))
                return created
        return _record_unresolved_scope(agent, message, event, text, operator)
    session = active_session(agent)
    from domains.dialogue_relation_learning import classify_relation_claim
    created = []
    clauses = _split_clauses(text, agent=agent)
    inherited_reporter = ""
    for index, (clause, connector) in enumerate(clauses):
        local = claim if len(clauses) == 1 else None
        reference_binding = None
        if local is None:
            if index:
                prior_clause = clauses[index - 1][0]
                prior_props = [proposition for proposition in created
                               if agent.s.node(proposition)["attrs"].get(
                                   "clause_index") == index - 1]
                clause, reference_binding = _resolve_same_turn_it(
                    agent, message, clause, index, prior_clause, prior_props)
            local = classify_relation_claim(
                clause, agent=agent, inherited_reporter=inherited_reporter)
        for frame in reversed(local.get("commitment_frames") or []):
            if frame.get("kind") in {"learned_commitment", "reported_speech"}:
                candidate = str(frame.get("source") or "").strip()
                if candidate.casefold() not in {
                        "", "speaker", "i", "we", "you", "they"}:
                    inherited_reporter = candidate
                    break
        frames = local.get("commitment_frames") or []
        if inherited_reporter:
            frames = [
                ({**frame, "source": inherited_reporter}
                 if frame.get("kind") == "reported_speech"
                 and frame.get("source_binding")
                 in _INHERITED_SOURCE_BINDINGS
                 and (not str(frame.get("source") or "").strip()
                      or str(frame.get("source") or "").strip() == "she"
                      or str(frame.get("source") or "").strip() == "he"
                      or str(frame.get("source") or "").strip() == "they")
                 else frame)
                for frame in frames]
        if not frames:
            continue
        # Record only clauses for which the existing learned/attribution
        # parser supplied a semantic frame; opaque unrelated fragments remain
        # in episodic memory and are never guessed into propositions.
        if not any(row.get("kind") in {
                "learned_commitment", "reported_speech", "learned_discourse_modifier",
                "correction"} for row in frames):
            continue
        created.extend(_materialize_frames(
            agent, message, event, session, frames, clause_index=index,
            connector=connector, claim=local,
            reference_binding=reference_binding))
    if not created and len(clauses) == 1:
        created.extend(_capture_selected_relation(
            agent, message, event, session, text, claim))
    if created:
        agent.inner.set_attr(message, "persistent_proposition_capture", "complete")
    return created


def _session_propositions(agent, message):
    session_id = str(agent.s.node(agent.agent)["attrs"].get(
        "active_persistent_conversation_id") or "default")
    session = next((node for node in agent.s.nodes("PersistentConversationSession")
                    if agent.s.node(node)["attrs"].get("session_id") == session_id), None)
    if session is None:
        return []
    return [node for node in agent.inner.neighbours(
        session, "contains_persistent_proposition") if agent.s.has_node(node)]


def _content_for(agent, proposition):
    children = []
    for edge in ("attitude_content", "reports_content", "frames_content"):
        children.extend(agent.inner.neighbours(proposition, edge))
    if children:
        return _content_for(agent, children[-1])
    return str(agent.s.node(proposition)["attrs"].get("content_surface") or "")


def _immediate_content(agent, proposition):
    for edge in ("attitude_content", "reports_content", "frames_content"):
        children = agent.inner.neighbours(proposition, edge)
        if children:
            return str(agent.s.node(children[-1])["attrs"].get("content_surface") or "")
    return str(agent.s.node(proposition)["attrs"].get("content_surface") or "")


def _render_nested_attitude(agent, proposition):
    """Render one retained attitude and any attitude directly in its scope."""
    attrs = agent.s.node(proposition)["attrs"]
    holder = str(attrs.get("holder") or "someone").strip()
    commitment = str(attrs.get("commitment") or "belief")
    children = list(agent.inner.neighbours(proposition, "attitude_content"))
    child = children[-1] if children else None
    if child is not None and str(agent.s.node(child)["attrs"].get(
            "predicate") or "").startswith("attitude:"):
        content = _render_nested_attitude(agent, child)
    elif child is not None:
        content = str(agent.s.node(child)["attrs"].get("content_surface") or "")
    else:
        content = str(attrs.get("content_surface") or "")
    content = content.strip(" .!?;")
    if commitment == "denial":
        phrase = f"denies that {content}"
    elif commitment == "uncertainty":
        phrase = f"doubts that {content}"
    elif commitment == "belief" and attrs.get("polarity") == "negated":
        phrase = f"does not believe that {content}"
    else:
        phrase = f"believes that {content}"
    return f"{holder} {phrase}"


def project_corrected_report(agent, correction):
    """Create a current report successor for a uniquely corrected report.

    The correction must already identify one earlier message from the same
    speaker. Projection is narrower still: exactly one source-linked reported
    proposition from that message must contain the quoted old wording. The old
    proposition remains in the graph as historical evidence.
    """
    if not agent.s.has_node(correction):
        return {"status": "unsupported", "reason": "missing_correction"}
    attrs = agent.s.node(correction)["attrs"]
    if (attrs.get("status") != "applied"
            or attrs.get("correction_alignment") != "unique_same_speaker_quoted_antecedent"):
        return {"status": "unsupported", "reason": "correction_not_uniquely_aligned"}
    try:
        target_id = int(attrs.get("target_message_id"))
        correction_message_id = int(attrs.get("source_message_id"))
    except (TypeError, ValueError):
        return {"status": "unsupported", "reason": "missing_message_ids"}
    target = next((node for node in agent.s.nodes("Message")
                   if int(node.value) == target_id), None)
    correction_message = next((node for node in agent.s.nodes("Message")
                               if int(node.value) == correction_message_id), None)
    if target is None or correction_message is None:
        return {"status": "unsupported", "reason": "message_missing"}
    session_id = str(attrs.get("session_id") or "")
    old = str(attrs.get("superseded_proposition") or "").strip(
        " \t\r\n\"“”'.,;:!?")
    revised = str(attrs.get("corrected_proposition") or "").strip(
        " \t\r\n\"“”'.,;:!?")
    if not old or not revised:
        return {"status": "unsupported", "reason": "empty_replacement"}
    candidates = []
    for proposition in agent.inner.neighbours(target, "contributes_persistent_proposition"):
        p_attrs = agent.s.node(proposition)["attrs"]
        if (p_attrs.get("session_id") != session_id
                or p_attrs.get("predicate") != "reported_speech"):
            continue
        content = _content_for(agent, proposition)
        match = re.search(re.escape(old), content, re.I)
        if match:
            candidates.append((proposition, content, match))
    if len(candidates) != 1:
        agent.inner.set_attr(correction, "corrected_report_projection_status",
                             "ambiguous_or_missing_source_report")
        return {"status": "unsupported", "reason": "report_target_not_unique",
                "candidate_count": len(candidates)}
    original, original_content, match = candidates[0]
    original_reporter = str(agent.s.node(original)["attrs"].get("holder") or "").strip()
    explicit_reporter = re.match(
        r"^\s*(?P<reporter>[A-Z][\w'-]*)\s+(?:says|said|reports|reported)\s+"
        r"(?P<content>.+?)\s*$", revised, re.I)
    if explicit_reporter:
        # If the correction explicitly changes the source identity, retain
        # that stated source instead of silently inheriting the old reporter.
        reporter = explicit_reporter.group("reporter").strip()
        current = explicit_reporter.group("content").strip(" \t\r\n.,;:!?\"“”")
    else:
        reporter = original_reporter
        current = re.sub(re.escape(old), revised, original_content, count=1, flags=re.I)
    if (current.casefold() == original_content.casefold()
            and reporter.casefold() == original_reporter.casefold()):
        return {"status": "unsupported", "reason": "replacement_did_not_change_report"}
    existing = [p for p in agent.s.nodes("Proposition")
                if agent.s.node(p)["attrs"].get("correction_id") == int(correction.value)
                and agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    if existing:
        return {"status": "already_projected", "proposition_id": int(existing[0].value)}

    event = next((node for node in agent.s.nodes("EpisodicEvent")
                  if agent.s.node(node)["attrs"].get(
                      "source_message_id") == correction_message_id), None)
    if not reporter:
        return {"status": "unsupported", "reason": "reporter_missing"}
    content_result = bridge_proposition_evidence(agent, {
        "schema": "neutral_proposition_evidence.v1",
        "kind": "explicit_neutral", "predicate": "asserted_clause",
        "arguments": {"content": current}, "polarity": "affirmed",
        "provider": "uniquely_aligned_dialogue_correction",
        "evidence_id": f"conversation-correction:{session_id}:{correction_message_id}:content",
        "commitment_status": "uncommitted",
    }, source_event=event)
    if not content_result.get("supported") or content_result.get("proposition") is None:
        return {"status": "unsupported", "reason": "corrected_content_not_materialized"}
    child = content_result["proposition"]
    child_attrs = {
        "session_id": session_id, "source_message_id": correction_message_id,
        "frame_kind": "correction_replacement_content", "holder": reporter,
        "content_surface": current, "epistemic_status": "attributed_not_verified",
        "parse_status": "explicit_unique_quoted_correction",
        "revision_status": "current",
    }
    for key, value in child_attrs.items():
        agent.inner.set_attr(child, key, value)
    parent_result = bridge_proposition_evidence(agent, {
        "schema": "neutral_proposition_evidence.v1",
        "kind": "explicit_neutral", "predicate": "reported_speech",
        "arguments": {"reporter": reporter, "content": str(int(child.value))},
        "polarity": "affirmed", "provider": "uniquely_aligned_dialogue_correction",
        "evidence_id": f"conversation-correction:{session_id}:{correction_message_id}:report",
        "commitment_status": "uncommitted",
    }, source_event=event)
    if not parent_result.get("supported") or parent_result.get("proposition") is None:
        return {"status": "unsupported", "reason": "corrected_report_not_materialized"}
    successor = parent_result["proposition"]
    successor_attrs = {
        "session_id": session_id, "source_message_id": correction_message_id,
        "frame_kind": "corrected_report", "commitment": "reported_speech",
        "holder": reporter, "content_surface": current,
        "epistemic_status": "attributed_not_verified",
        "parse_status": "explicit_unique_quoted_correction",
        "revision_status": "current", "correction_id": int(correction.value),
    }
    for key, value in successor_attrs.items():
        agent.inner.set_attr(successor, key, value)
    active_session = next((node for node in agent.s.nodes("PersistentConversationSession")
                           if agent.s.node(node)["attrs"].get("session_id") == session_id), None)
    if active_session is not None:
        agent.inner.add_edge_unchecked(active_session, "contains_persistent_proposition", successor)
    agent.inner.add_edge_unchecked(correction_message, "contributes_persistent_proposition", successor)
    agent.inner.add_edge_unchecked(successor, "supported_by_source_message", correction_message)
    agent.inner.add_edge_unchecked(successor, "reports_content", child)
    agent.inner.add_edge_unchecked(original, "superseded_by_persistent_proposition", successor)
    agent.inner.add_edge_unchecked(original, "revised_by_proposition_commitment_correction", correction)
    agent.inner.add_edge_unchecked(correction, "establishes_corrected_report", successor)
    # The reported content is also materialized as a proposition node. Mark
    # that nested content historical with its report parent, unless another
    # still-current report independently supports the same node. Otherwise a
    # decision query can accidentally see both old and corrected values and
    # treat the superseded value as live conflicting evidence.
    old_contents = list(agent.inner.neighbours(original, "reports_content"))
    all_reports = [p for p in agent.s.nodes("Proposition")
                   if agent.s.node(p)["attrs"].get("session_id") == session_id
                   and agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    for old_content in old_contents:
        other_parents = [p for p in all_reports if p != original
                         and old_content in agent.inner.neighbours(p, "reports_content")]
        has_current_support = any(
            agent.s.node(p)["attrs"].get("revision_status")
            != "superseded_but_retained" for p in other_parents)
        agent.inner.set_attr(
            old_content, "revision_status",
            "current" if has_current_support else "superseded_but_retained")
    agent.inner.set_attr(original, "revision_status", "superseded_but_retained")
    agent.inner.set_attr(correction, "corrected_report_projection_status", "applied")
    agent.inner.set_attr(correction, "corrected_report_proposition_id", int(successor.value))
    return {"status": "applied", "proposition_id": int(successor.value),
            "original_proposition_id": int(original.value),
            "content": current, "reporter": reporter}


def _reporters_for(agent, proposition, reports):
    """Return only report sources whose nested content contains this claim."""
    target = int(proposition.value)

    def contains(node, seen):
        current = int(node.value)
        if current == target:
            return True
        if current in seen:
            return False
        seen.add(current)
        return any(contains(child, seen)
                   for edge in ("attitude_content", "reports_content", "frames_content")
                   for child in agent.inner.neighbours(node, edge))

    return [report for report in reports if contains(report, set())]


def _message_relation(agent, message):
    return _selected_relation_and_frame(agent, message)[0]


def _predicate_lemma(surface: str) -> str:
    value = str(surface or "").strip(".,;:?!").casefold()
    try:
        from domains.wordnet_membership import lemmas
        values = lemmas(value, "v")
        if values and len(values) == 1:
            return values[0].casefold()
    except Exception:
        pass
    return value


@lru_cache(maxsize=512)
def _semantic_lemma_family(surface: str) -> frozenset[str]:
    """Return a grounded lexical family from the local WordNet index.

    This is morphology and derivation evidence only; it does not choose a
    discourse referent or commitment. The query binder below requires a unique
    graph match after this lexical comparison.
    """
    token = str(surface or "").casefold().strip(".,;:?!'\"“”‘’")
    token = re.sub(r"'s$", "", token)
    if not token:
        return frozenset()
    forms = {token}
    try:
        from domains.binding_resolver import _wn
        wn = _wn()
        if wn is None:
            return frozenset(forms)
        for pos in (wn.NOUN, wn.VERB, wn.ADJ, wn.ADV):
            lemma = wn.morphy(token, pos) or token
            forms.add(lemma.casefold())
            for synset in wn.synsets(lemma, pos=pos):
                for item in synset.lemmas("eng"):
                    forms.add(item.name().replace("_", " ").casefold())
                    forms.update(form.name().replace("_", " ").casefold()
                                 for form in item.derivationally_related_forms())
    except Exception:
        pass
    return frozenset(forms)


def _frame_content_tokens(agent, message) -> list[str]:
    relation = _message_relation(agent, message)
    interpretation_id = agent.s.node(message)["attrs"].get(
        "communication_interpretation_id")
    frame = {}
    if interpretation_id is not None and agent.s.has_node(interpretation_id):
        try:
            frame = json.loads(agent.s.node(interpretation_id)["attrs"].get(
                "selected_frame_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            pass
    surfaces = [str(row.get("surface") or "") for row in frame.get("elements", [])
                if isinstance(row, dict) and row.get("role") not in {"function", "focus"}
                and (row.get("pos") in {"noun", "verb", "adj", "adv", "pronoun"}
                     or row.get("role") == "gap")]
    predicate = str((relation.get("predicate") or {}).get("surface") or "")
    subject = str((relation.get("subject") or {}).get("surface") or "")
    excluded = {token.casefold() for token in re.findall(
        r"[\w’'-]+", f"{predicate} {subject}")}
    return [token for surface in surfaces
            for token in re.findall(r"[\w’'-]+", surface)
            if token.casefold() not in excluded]


def _semantic_overlap(left: list[str], right: list[str]) -> int:
    """Count distinct query concepts grounded in a candidate proposition."""
    candidate_families = [_semantic_lemma_family(token) for token in right]
    matched = set()
    for token in left:
        family = _semantic_lemma_family(token)
        if len(token) < 3 or not family:
            continue
        if any(family & candidate for candidate in candidate_families):
            matched.add(min(family))
    return len(matched)


def _learned_operator_families(agent, commitment: str) -> list[frozenset[str]]:
    """Read semantic operators from retained construction evidence."""
    families = []
    ignored = {"<participant>", "i", "you", "we", "they", "he", "she",
               "it", "that", "whether", "honestly", "apparently", "reportedly"}
    for node in agent.s.nodes("LearnedPropositionCommitmentConstruction"):
        attrs = agent.s.node(node)["attrs"]
        if attrs.get("status") != "retained" or attrs.get("commitment") != commitment:
            continue
        try:
            tokens = json.loads(attrs.get("prefix_tokens_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        for token in tokens:
            if token not in ignored:
                family = _semantic_lemma_family(str(token))
                if family:
                    families.append(family)
    return families


def _operation_commitments(agent, surface: str, context: str = "",
                           families_by_commitment: dict | None = None) -> set[str]:
    query_family = _semantic_lemma_family(surface)
    if not query_family:
        return set()
    commitments = set()
    for commitment in {"belief", "uncertainty", "denial", "cessation"}:
        if (commitment == "cessation"
                and not re.search(r"\b(?:no\s+longer|stopped|ceased|ended)\b",
                                  context, re.I)):
            continue
        if families_by_commitment is not None:
            if commitment not in families_by_commitment:
                families_by_commitment[commitment] = _learned_operator_families(
                    agent, commitment)
            families = families_by_commitment[commitment]
        else:
            families = _learned_operator_families(agent, commitment)
        if any(query_family & family for family in families):
            commitments.add(commitment)
    return commitments


def _query_answer(agent, message, propositions):
    text = str(agent.s.node(message)["attrs"].get("text") or "").strip()
    folded = text.casefold()
    message_attrs = agent.s.node(message)["attrs"]
    is_question = (
        "?" in text
        or message_attrs.get("speech_act") == "question"
        or message_attrs.get("dialogue_act") == "question"
        or bool(re.match(
            r"\s*(?:who|what|when|where|why|how|which|should|could|would|must|"
            r"do|does|did|is|are|was|were|can)\b", folded)))
    if not is_question:
        return None
    query_relation = _message_relation(agent, message)
    operator_families_cache = {}
    query_predicate = query_relation.get("predicate") or {}
    query_subject = query_relation.get("subject") or {}
    query_focus = str(query_relation.get("focus") or "")
    session_id = str(agent.s.node(agent.agent)["attrs"].get(
        "active_persistent_conversation_id") or "default")
    query_tokens = [token for token in re.findall(r"[\w’'-]+", text.casefold())
                    if token not in {"what", "why", "did", "does", "do", "is",
                                     "are", "was", "were", "the", "a", "an",
                                     "if", "then", "happen", "happens", "would",
                                     "could", "should", "please"}]
    def scope_lexical_forms(tokens):
        forms = set()
        for token in tokens:
            value = token.casefold()
            forms.add(value)
            if value.endswith("ies") and len(value) > 4:
                forms.add(value[:-3] + "y")
            if value.endswith("ed") and len(value) > 4:
                base = value[:-2]
                forms.add(base)
                if base.endswith("e"):
                    forms.add(base[:-1])
            if value.endswith("s") and len(value) > 3:
                forms.add(value[:-1])
        return forms

    query_scope_forms = scope_lexical_forms(query_tokens)
    scoped_candidates = [node for node in agent.s.nodes(
        "PersistentConversationClauseRelation")
        if agent.s.node(node)["attrs"].get("session_id") == session_id]
    if re.search(r"\bif\b", folded):
        matched = []
        for scoped in scoped_candidates:
            if agent.s.node(scoped)["attrs"].get("operator") != "conditional":
                continue
            antecedents = agent.inner.neighbours(scoped, "has_antecedent")
            consequents = agent.inner.neighbours(scoped, "has_consequent")
            if len(antecedents) != 1 or len(consequents) != 1:
                continue
            content = str(agent.s.node(antecedents[0])["attrs"].get(
                "content_surface") or "")
            score = len(query_scope_forms & scope_lexical_forms(
                re.findall(r"[\w’'-]+", content)))
            if score >= 2:
                matched.append((score, scoped, antecedents[0], consequents[0]))
        if matched:
            best = max(row[0] for row in matched)
            selected = [row for row in matched if row[0] == best]
            if len(selected) == 1:
                _, scoped, antecedent, consequent = selected[0]
                attrs = agent.s.node(scoped)["attrs"]
                a = str(agent.s.node(antecedent)["attrs"].get(
                    "content_surface") or "").strip(".,;:?!")
                c = str(agent.s.node(consequent)["attrs"].get(
                    "content_surface") or "").strip(".,;:?!")
                expectation_query = bool(re.search(
                    r"\b(?:should|expect|predict|likely|recommend)\b", folded))
                if expectation_query:
                    receipts = [receipt for receipt in agent.inner.neighbours(
                        antecedent, "has_independent_verification_receipt")
                        if agent.s.node(receipt).get("type")
                        == "IndependentDialogueVerificationReceipt"
                        and agent.s.node(receipt)["attrs"].get("origin")
                        == "authenticated_external_evidence_provider"]
                    supported = [r for r in receipts if agent.s.node(r)["attrs"].get(
                        "status") == "verified"]
                    refuted = [r for r in receipts if agent.s.node(r)["attrs"].get(
                        "status") == "refuted"]
                    evidence = [antecedent, consequent]
                    if supported and refuted:
                        surface = (f"Independent observations conflict about whether {a}. "
                                   f"The retained conditional predicts {c} if that holds, "
                                   "but I can't recommend expecting it; the consequent "
                                   "is not an observed event.")
                        return (surface, "persistent_conditional_withheld_conflicting_antecedent",
                                evidence)
                    if refuted:
                        receipt = refuted[-1]
                        observation = str(agent.s.node(receipt)["attrs"].get(
                            "verified_content") or "the condition is false").strip(
                                " .;:?!")
                        surface = (f"Independent evidence from {agent.s.node(receipt)['attrs'].get('verifier')} "
                                   f"records {observation}. The antecedent {a} is refuted, "
                                   f"so the conditional does not support expecting {c}. "
                                   "It does not establish whether the consequent occurred.")
                        return (surface, "persistent_conditional_antecedent_refuted",
                                evidence)
                    if supported:
                        receipt = supported[-1]
                        observation = str(agent.s.node(receipt)["attrs"].get(
                            "verified_content") or a).strip(" .;:?!")
                        surface = (f"Independent evidence from {agent.s.node(receipt)['attrs'].get('verifier')} "
                                   f"supports the antecedent ({observation}). The "
                                   f"conditional predicts {c}, but it does not verify "
                                   "that the consequent occurred.")
                        return (surface, "persistent_conditional_antecedent_supported",
                                evidence)
                    surface = (f"The retained conditional predicts {c} if {a}, but "
                               "there is no independent evidence here that the antecedent "
                               "holds. I can't recommend expecting the consequent; it "
                               "remains an unobserved conditional outcome.")
                    return (surface, "persistent_conditional_antecedent_unknown",
                            evidence)
                surface = (f"The retained conditional says: if {a}, then {c}. "
                           "It does not establish that either event occurred.")
                return (surface, "persistent_conditional_consequence_retrieval",
                        [antecedent, consequent])
    if re.match(r"\s*why\b", folded):
        matched = []
        for scoped in scoped_candidates:
            if agent.s.node(scoped)["attrs"].get("operator") != "causal":
                continue
            causes = agent.inner.neighbours(scoped, "has_cause")
            effects = agent.inner.neighbours(scoped, "has_effect")
            if len(causes) != 1 or len(effects) != 1:
                continue
            content = str(agent.s.node(effects[0])["attrs"].get(
                "content_surface") or "")
            score = len(query_scope_forms & scope_lexical_forms(
                re.findall(r"[\w’'-]+", content)))
            if score >= 2:
                matched.append((score, scoped, causes[0], effects[0]))
        if matched:
            best = max(row[0] for row in matched)
            selected = [row for row in matched if row[0] == best]
            if len(selected) == 1:
                _, scoped, cause, effect = selected[0]
                attrs = agent.s.node(scoped)["attrs"]
                source = str(attrs.get("source_speaker") or "the speaker")
                cause_text = str(agent.s.node(cause)["attrs"].get(
                    "content_surface") or "").strip(".,;:?!")
                effect_text = str(agent.s.node(effect)["attrs"].get(
                    "content_surface") or "").strip(".,;:?!")
                disagreements = []
                for proposition in propositions:
                    proposition_attrs = agent.s.node(proposition)["attrs"]
                    if proposition_attrs.get("commitment") != "denial":
                        continue
                    holder = str(proposition_attrs.get("holder") or "")
                    if not holder or holder.casefold() == source.casefold():
                        continue
                    denied_content = _content_for(agent, proposition)
                    # The query usually names the effect ("Why did the
                    # machine start?"), while the denial addresses the cause.
                    # Compare the denial to the scoped cause itself.
                    overlap = len(scope_lexical_forms(
                        re.findall(r"[\w’'-]+", cause_text)) &
                        scope_lexical_forms(re.findall(r"[\w’'-]+", denied_content)))
                    if overlap >= 2:
                        disagreements.append((holder, proposition))
                if disagreements:
                    names = sorted({holder for holder, _ in disagreements})
                    surface = (f"{source} attributed {effect_text} to {cause_text}, "
                               f"but {', '.join(names)} deny that {cause_text}. "
                               "These are conflicting attributed accounts; no "
                               "independent evidence establishes the cause or effect.")
                    return (surface, "persistent_causal_explanation_disputed",
                            [cause, effect]
                            + [proposition for _, proposition in disagreements])
                surface = (f"{source} gave {cause_text} as the reason for "
                           f"{effect_text}. This is an attributed explanation, "
                           "not independent verification of either event or the cause.")
                return (surface, "persistent_causal_explanation_retrieval",
                        [cause, effect])
    asks_time = (query_focus == "time" or re.search(r"\bwhat\s+time\b", folded))
    if (asks_time and isinstance(query_predicate, dict)
            and isinstance(query_subject, dict)):
        predicate = _predicate_lemma(query_predicate.get("surface", ""))
        subject = str(query_subject.get("surface") or "").strip(
            ".,;:?!").casefold()
        candidates = []
        if predicate and subject:
            for proposition in propositions:
                attrs = agent.s.node(proposition)["attrs"]
                if (attrs.get("epistemic_status") != "speaker_asserted_not_verified"
                        or _predicate_lemma(attrs.get("predicate_surface", "")) != predicate
                        or str(attrs.get("subject_surface") or "").strip(
                            ".,;:?!").casefold() != subject):
                    continue
                values = [(agent.s.node(arg)["attrs"].get("role"),
                           agent.s.node(arg)["attrs"].get("value"))
                          for arg in agent.inner.neighbours(proposition, "has_argument")
                          if str(agent.s.node(arg)["attrs"].get("role", "")).startswith("time")]
                candidates.extend((proposition, str(role), str(value))
                                  for role, value in values if value)
        if len(candidates) == 1:
            proposition, time_role, time_value = candidates[0]
            holder = str(agent.s.node(proposition)["attrs"].get("holder") or "the speaker")
            predicate_surface = str(agent.s.node(proposition)["attrs"].get(
                "predicate_surface") or predicate)
            preposition = (time_role.removeprefix("time_")
                           if time_role.startswith("time_") else "at")
            return (f"{holder} said the {subject} {predicate_surface} {preposition} {time_value}. "
                    "I have not independently verified that time.",
                    "persistent_role_query_time", [proposition])
    attributed = [p for p in propositions
                  if agent.s.node(p)["attrs"].get("epistemic_status")
                  in {"attributed_not_verified", "speaker_asserted_not_verified"}]
    corrections = [node for node in agent.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(node)["attrs"].get("session_id") == session_id
                   and agent.s.node(node)["attrs"].get("status") == "applied"]
    revision_query = re.search(
        r"\bwhat\s+(?:did|have)\s+(?:i|we|you|[\w'-]+)\s+"
        r"(?:revise|revised|correct|corrected|change|changed)\b", folded)
    earlier_query = re.search(
        r"\bwhat\s+(?:did\s+)?(?:i|we|you|[\w'-]+)\s+"
        r"(?:say|plan|think)\s+(?:before|originally|earlier)\b", folded)
    named_report_history_query = re.search(
        r"\bwhat\s+did\s+(?!(?:i|we|you|he|she|they|it)\b)[\w'-]+\s+"
        r"(?:say|report|recommend|suggest)\s+"
        r"(?:before|originally|earlier)\b", folded)
    if revision_query or (earlier_query and not named_report_history_query):
        candidates = corrections
        if len(candidates) == 1:
            correction = candidates[0]
            attrs = agent.s.node(correction)["attrs"]
            old = str(attrs.get("superseded_proposition") or "").strip()
            revised = str(attrs.get("corrected_proposition") or "").strip()
            if old and revised:
                if earlier_query:
                    surface = (f"The earlier statement was: {old}. It remains in the "
                               "conversation history; a later speaker correction does "
                               "not establish either version as a world fact.")
                    basis = "persistent_correction_historical_retrieval"
                else:
                    surface = (f"The speaker revised “{old}” to “{revised}”. "
                               "The earlier statement remains in the history; this is "
                               "an attributed correction, not independent verification.")
                    basis = "persistent_correction_current_retrieval"
                return surface, basis, [correction]
    if not attributed:
        return None
    reports = [p for p in attributed
               if agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    attitudes = [p for p in attributed
                 if str(agent.s.node(p)["attrs"].get("predicate", "")).startswith("attitude:")]
    attitude_query = re.search(
        r"\b(?:what\s+(?:does|did)|does|did)\s+"
        r"(?P<holder>[a-z][\w'-]*)\s+"
        r"(?P<operator>think|thinks|believe|believes|deny|denies|doubt|doubts)\b",
        folded)
    if attitude_query:
        holder = attitude_query.group("holder").casefold()
        operator = attitude_query.group("operator")
        wanted_commitment = (
            "denial" if operator.startswith("den") else
            "uncertainty" if operator.startswith("doubt") else "belief")
        candidates = [proposition for proposition in attitudes
                      if agent.s.node(proposition)["attrs"].get("commitment")
                      == wanted_commitment
                      and str(agent.s.node(proposition)["attrs"].get("holder") or "")
                      .casefold() == holder]
        if len(candidates) == 1:
            proposition = candidates[0]
            attrs = agent.s.node(proposition)["attrs"]
            nested = list(agent.inner.neighbours(proposition, "attitude_content"))
            nested_attitude = next((child for child in nested
                                    if str(agent.s.node(child)["attrs"].get(
                                        "predicate") or "").startswith("attitude:")),
                                   None)
            content = (_render_nested_attitude(agent, nested_attitude)
                       if nested_attitude is not None
                       else _content_for(agent, proposition)).strip(" .!?;")
            if content:
                if wanted_commitment == "belief" and attrs.get("polarity") == "negated":
                    surface = (f"The conversation records that {holder.title()} does not "
                               f"believe that {content}. That does not mean {holder.title()} "
                               "believes the opposite; the underlying claim remains unverified.")
                    basis = "persistent_negated_belief_retrieval"
                elif wanted_commitment == "denial":
                    surface = (f"The conversation records {holder.title()} denying that "
                               f"{content}. That is an attributed denial; it does not "
                               "independently establish that the claim is false.")
                    basis = "persistent_denial_attitude_retrieval"
                elif wanted_commitment == "uncertainty":
                    surface = (f"The conversation records {holder.title()} doubting that "
                               f"{content}. Doubt does not establish the opposite claim.")
                    basis = "persistent_uncertainty_attitude_retrieval"
                else:
                    surface = (f"The conversation records {holder.title()} believing that "
                               f"{content}. This is an attributed view, not independent confirmation.")
                    basis = "persistent_belief_attitude_retrieval"
                return surface, basis, [proposition]
        if len(candidates) > 1:
            return (f"I found multiple {wanted_commitment} attitudes from "
                    f"{holder.title()}. Which claim do you mean?",
                    "persistent_attitude_clarification", candidates)
    revision_query = re.search(
        r"\bwhat\s+(?:does|did)\s+([\w'-]+)\s+"
        r"(?:(now|currently)\s+)?"
        r"(?:say|says|report|reports|recommend|recommends|suggest|suggests)\b"
        r"(?:\s+(before|earlier|originally))?",
        folded)
    if revision_query:
        holder = revision_query.group(1).casefold()
        temporal = (revision_query.group(2) or revision_query.group(3) or "").casefold()
        candidates = [p for p in reports
                      if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                      == holder]
        wanted = ("superseded_but_retained" if temporal in {"before", "earlier", "originally"}
                  else "current" if temporal in {"now", "currently"} else "")
        if wanted:
            candidates = [p for p in candidates
                          if agent.s.node(p)["attrs"].get("revision_status") == wanted]
        if len(candidates) == 1:
            proposition = candidates[0]
            content = _content_for(agent, proposition).strip()
            content = re.sub(r"^(?:says|said|reports?|reported)\s+", "", content,
                             flags=re.I).rstrip(" .")
            if content:
                label = "historical" if wanted == "superseded_but_retained" else "current"
                return (f"{holder.title()}'s {label} reported statement is: {content}. "
                        "This is attributed conversation evidence, not independent verification.",
                        "persistent_corrected_report_" + label,
                        [proposition])
        if wanted and candidates:
            return (f"I found multiple {wanted.replace('_', ' ')} reports from "
                    f"{holder.title()}; which one do you mean?",
                    "persistent_corrected_report_ambiguous", candidates)
    # Bind wh-roles in the selected comprehension to proposition roles rather
    # than requiring a fixed surface question template. A request for the
    # source of a report addresses the reporter slot in a retained report frame.
    query_objects = [str(row.get("surface") or "").casefold()
                     for row in query_relation.get("objects", [])
                     if isinstance(row, dict)]
    query_obliques = [str(row.get("surface") or "").casefold()
                      for row in query_relation.get("obliques", [])
                      if isinstance(row, dict)]
    report_candidates = reports
    source_question = re.search(r"\bwho\b.*\breport(?:ed|s)?\b", folded)
    if source_question and reports:
        if len(reports) > 1:
            stop = {"who", "reported", "report", "reports", "that", "the",
                    "a", "an", "did", "does", "say", "says", "said"}
            topic_tokens = list(dict.fromkeys(
                _frame_content_tokens(agent, message)
                + [token for token in re.findall(r"[\w’'-]+", folded)
                   if token.casefold() not in stop]))
        else:
            topic_tokens = []
        if len(reports) > 1:
            scored_reports = [(proposition, _semantic_overlap(
                topic_tokens, re.findall(r"[\w’'-]+", _content_for(agent, proposition))))
                for proposition in reports]
            best_score = max((score for _, score in scored_reports), default=0)
            best_reports = [proposition for proposition, score in scored_reports
                            if score == best_score and score > 0]
            report_candidates = best_reports
        if len(report_candidates) == 1:
            selected = report_candidates[0]
            selected_attrs = agent.s.node(selected)["attrs"]
            source = str(selected_attrs.get("holder") or "").strip()
            claim = _content_for(agent, selected)
            if source and claim:
                if selected_attrs.get("source_binding") in _INHERITED_SOURCE_BINDINGS:
                    surface = (f"The continuation most likely keeps {source} as the source; "
                               f"I can't rule out that the speaker said it. {source} reported "
                               f"that {claim}. The report is not independently verified.")
                else:
                    surface = (f"{source} is the source of this report. {source} reported "
                               f"that {claim}. The content is not independently verified.")
                return (surface,
                        "persistent_report_source_content_retrieval", [selected])
        if len(report_candidates) != 1:
            return ("I found multiple reports and can't identify which source you mean. "
                    "Which reported claim should I check?",
                    "persistent_report_source_clarification", reports)
    if (query_focus == "agent" and "source" in query_objects
            and "report" in query_obliques and len(report_candidates) == 1):
        source = str(agent.s.node(report_candidates[0])["attrs"].get("holder") or "").strip()
        if source:
            return (f"{source} is the source of the report in this conversation. "
                    "That identifies who reported the claim; it does not establish "
                    "the reported content as true.",
                    "persistent_reporter_role_retrieval", report_candidates)

    # Agreement is a relation between two supported attitudes about the same
    # content. A reporter is not automatically a co-believer in the reported
    # content, and one speaker's doubt cannot establish consensus.
    if _predicate_lemma(query_predicate.get("surface", "")) == "agree":
        known_holders = {str(agent.s.node(p)["attrs"].get("holder") or "").strip()
                         for p in [*attitudes, *reports]}
        named = [holder for holder in known_holders if holder and re.search(
            rf"(?<!\w){re.escape(holder)}(?!\w)", text, re.I)]
        if len(named) >= 2:
            named = sorted(named, key=str.casefold)[:2]
            by_holder = {
                holder: [p for p in attitudes
                         if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                         == holder.casefold()]
                for holder in named
            }
            if any(len(by_holder[holder]) != 1 for holder in named):
                represented = []
                for holder in named:
                    for proposition in by_holder[holder]:
                        content = _content_for(agent, proposition)
                        commitment = agent.s.node(proposition)["attrs"].get("commitment")
                        if content:
                            represented.append(f"{holder} is recorded as {commitment}: {content}")
                detail = (" The available record is " + "; ".join(represented) + "."
                          if represented else "")
                return ("I can't infer agreement from this conversation. A report "
                        "from one person does not establish the other person's view."
                        + detail,
                        "persistent_agreement_requires_two_attitudes",
                        [*by_holder[named[0]], *by_holder[named[1]],
                         *[p for p in reports if str(agent.s.node(p)["attrs"].get(
                             "holder") or "").casefold() in {
                                 holder.casefold() for holder in named}]] )
            first, second = (by_holder[named[0]][0], by_holder[named[1]][0])
            first_content, second_content = _content_for(agent, first), _content_for(agent, second)
            if (first_content.casefold() == second_content.casefold()
                    and agent.s.node(first)["attrs"].get("commitment")
                    == agent.s.node(second)["attrs"].get("commitment")):
                return (f"The retained conversation attributes the same "
                        f"{agent.s.node(first)['attrs'].get('commitment')} about "
                        f"“{first_content}” to {named[0]} and {named[1]}. This is "
                        "reported agreement, not independent confirmation.",
                        "persistent_agreement_shared_attributed_attitude", [first, second])
            return (f"I can't infer agreement: the retained statements from "
                    f"{named[0]} and {named[1]} do not establish the same attitude "
                    "toward a single proposition.",
                    "persistent_agreement_distinct_or_conflicting_attitudes",
                    [first, second])

    # Resolve a selection question about an attitude by comparing its parsed
    # predicate with retained construction operators and its parsed topic with
    # the attitude's linked content. The learner's acquired construction set
    # supplies the operation class; local lexical derivation supports forms such
    # as adjective 'doubtful' from the learned verb 'doubt'.
    query_predicate_surface = str(query_predicate.get("surface") or "").strip()
    if query_focus == "selection" and query_predicate_surface and attitudes:
        try:
            operation_commitments = _operation_commitments(
                agent, query_predicate_surface, context=text,
                families_by_commitment=operator_families_cache)
            topic_tokens = _frame_content_tokens(agent, message)
            matched = []
            for proposition in attitudes:
                attrs = agent.s.node(proposition)["attrs"]
                if attrs.get("commitment") not in operation_commitments:
                    continue
                content = _content_for(agent, proposition)
                score = _semantic_overlap(
                    topic_tokens, re.findall(r"[\w’'-]+", content))
                if score >= 2:
                    matched.append((proposition, score))
            if matched:
                best = max(score for _, score in matched)
                selected = [node for node, score in matched if score == best]
                holders = {str(agent.s.node(node)["attrs"].get("holder") or "").strip()
                           for node in selected}
                holders.discard("")
                if len(selected) == 1 and len(holders) == 1:
                    holder = next(iter(holders))
                    selected_attrs = agent.s.node(selected[0])["attrs"]
                    selected_content = _content_for(agent, selected[0])
                    report_chain = [r for p in selected
                                    for r in _reporters_for(agent, p, reports)]
                    reporters = sorted({str(agent.s.node(r)["attrs"].get("holder") or "")
                                        for r in report_chain
                                        if agent.s.node(r)["attrs"].get("holder")})
                    attribution = (f" as {', '.join(reporters)} reported"
                                   if reporters else " in the retained conversation")
                    return (f"{holder} is represented as doubting that "
                            f"{selected_content}{attribution}. This is "
                            "an attributed view, not independent confirmation.",
                            "persistent_semantic_holder_retrieval",
                            selected + report_chain)
        except (ImportError, TypeError, ValueError, json.JSONDecodeError):
            pass

    # An unparsed content wh-question may still identify an existing holder
    # and operator. Resolve its requested proposition from semantic topic
    # overlap only when one retained attitude is uniquely supported.
    if not query_relation and attitudes:
        names = {str(agent.s.node(p)["attrs"].get("holder") or "")
                 for p in attitudes}
        named_holders = [name for name in names if name and re.search(
            rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I)]
        lexical_tokens = re.findall(r"[\w’'-]+", text)
        operator_commitments = set()
        for token in lexical_tokens:
            operator_commitments.update(_operation_commitments(
                agent, token, context=text,
                families_by_commitment=operator_families_cache))
        stop = {"what", "is", "was", "the", "a", "an", "of", "about", "does",
                "do", "did", "whose", "which", "person", "claim", "report",
                "source", "to", "that", "this", "and", "or", "at", "for"}
        names_folded = {name.casefold() for name in named_holders}
        topic_tokens = [token for token in lexical_tokens
                        if token.casefold() not in stop | names_folded
                        and not _operation_commitments(
                            agent, token, context=text,
                            families_by_commitment=operator_families_cache)
                        and len(token) > 2]
        if len(named_holders) == 1 and operator_commitments and topic_tokens:
            holder = named_holders[0]
            candidates = []
            for proposition in attitudes:
                attrs = agent.s.node(proposition)["attrs"]
                if (str(attrs.get("holder") or "").casefold() != holder.casefold()
                        or attrs.get("commitment") not in operator_commitments):
                    continue
                content = _content_for(agent, proposition)
                score = _semantic_overlap(topic_tokens,
                                          re.findall(r"[\w’'-]+", content))
                if score >= 1:
                    candidates.append((proposition, content, score))
            if candidates:
                best = max(score for _, _, score in candidates)
                selected = [row for row in candidates if row[2] == best]
                contents = {row[1] for row in selected}
                if len(contents) == 1:
                    source_nodes = [row[0] for row in selected]
                    report_chain = [r for p in source_nodes
                                    for r in _reporters_for(agent, p, reports)]
                    reporters = sorted({str(agent.s.node(r)["attrs"].get("holder") or "")
                                        for r in report_chain
                                        if agent.s.node(r)["attrs"].get("holder")})
                    attribution = (f" {', '.join(reporters)} reported this view."
                                   if reporters else "")
                    return (f"{holder} is represented as doubting that "
                            f"{next(iter(contents))}.{attribution} The departure claim "
                            "remains unverified.",
                            "persistent_semantic_content_retrieval",
                            source_nodes + report_chain)

    # A decision question can be answered only if the matching record supplies
    # independent evidence. Attributed or unverified statements support a
    # reason to check, not an operational recommendation.
    predicate_surface = str(query_predicate.get("surface") or "").casefold()
    is_decision_question = (
        predicate_surface in {"should", "could", "would", "must"}
        or bool(re.match(r"\s*(?:should|could|would|must)\b", folded)))
    if is_decision_question:
        # Retain both selected typed roles and explicit lexical details from
        # the question. Parsers commonly place times inside a compound object
        # (“six o'clock departure”), so omitting that number makes the query
        # miss the very claim its answer must qualify.
        decision_stop = {"should", "could", "would", "must", "we", "i", "you",
                         "they", "schedule", "scheduling", "around", "from",
                         "this", "that", "the", "a", "an", "is", "are",
                         "do", "does", "did", "what", "when", "where",
                         "information", "use", "to", "for", "o'clock"}
        topic_tokens = list(dict.fromkeys(
            _frame_content_tokens(agent, message)
            + [token for token in re.findall(r"[\w’'-]+", folded)
               if token.casefold() not in decision_stop]))
        requested_times = set(re.findall(
            r"\b(?:six|seven|eight|nine|ten|noon|midnight|\d{1,2}(?::\d{2})?)\b",
            folded))
        matches = []
        correction_message_ids = {
            str(agent.s.node(correction)["attrs"].get("source_message_id"))
            for correction in agent.s.nodes("PropositionCommitmentCorrection")
            if agent.s.node(correction)["attrs"].get("session_id") == session_id
            and agent.s.node(correction)["attrs"].get("status") == "applied"
        }
        for proposition in propositions:
            attrs = agent.s.node(proposition)["attrs"]
            # A correction leaves the earlier proposition available for
            # historical questions, but it must not compete with its current
            # successor when selecting evidence for an operational decision.
            if attrs.get("revision_status") == "superseded_but_retained":
                continue
            # The raw language projection of a correction mentions both the
            # old and replacement wording. It is evidence that a correction
            # was uttered, not a current claim about both values. Only the
            # explicit successor report/content nodes may inform this query.
            if (str(attrs.get("source_message_id")) in correction_message_ids
                    and attrs.get("frame_kind") not in {
                        "corrected_report", "correction_replacement_content"}):
                continue
            content = _content_for(agent, proposition)
            if not content:
                content = str(attrs.get("content_surface") or "")
            content_times = set(re.findall(
                r"\b(?:six|seven|eight|nine|ten|noon|midnight|\d{1,2}(?::\d{2})?)\b",
                content.casefold()))
            if requested_times and not content_times:
                continue
            if (attrs.get("epistemic_status") in {
                    "attributed_not_verified", "speaker_asserted_not_verified",
                    "trusted_source_report_not_verified"}
                    and _semantic_overlap(topic_tokens,
                                          re.findall(r"[\w’'-]+", content)) >= 2):
                matches.append(proposition)
        unique_contents = {(_content_for(agent, proposition)
                            or str(agent.s.node(proposition)["attrs"].get(
                                "content_surface") or ""))
                           for proposition in matches}
        unique_contents.discard("")
        trusted_matches = [p for p in matches if agent.s.node(p)["attrs"].get(
            "epistemic_status") == "trusted_source_report_not_verified"]
        verified = []
        refuted = []
        for proposition in matches:
            for receipt in agent.inner.neighbours(
                    proposition, "has_independent_verification_receipt"):
                receipt_attrs = agent.s.node(receipt)["attrs"]
                if (agent.s.node(receipt).get("type")
                        == "IndependentDialogueVerificationReceipt"
                        and receipt_attrs.get("origin")
                        == "authenticated_external_evidence_provider"):
                    if receipt_attrs.get("status") == "verified":
                        verified.append((proposition, receipt))
                    elif receipt_attrs.get("status") == "refuted":
                        refuted.append((proposition, receipt))
        verified_values = {str(agent.s.node(receipt)["attrs"].get(
            "verified_content") or "") for _, receipt in verified}
        verified_values.discard("")
        refuted_values = {str(agent.s.node(receipt)["attrs"].get(
            "verified_content") or "") for _, receipt in refuted}
        refuted_values.discard("")
        if (len(verified_values) > 1
                or (verified_values and refuted_values)
                or len(refuted_values) > 1):
            evidence_nodes = [p for p, _ in verified + refuted]
            return ("Independent verification records conflict, so I can't recommend a plan; check the current evidence.",
                    "persistent_decision_withheld_conflicting_verifications",
                    evidence_nodes)
        if len(verified_values) == 1:
            verified_content = next(iter(verified_values))
            requested = set(re.findall(
                r"\b(?:six|seven|eight|nine|ten|noon|midnight|\d{1,2}(?::\d{2})?)\b",
                folded))
            verified_times = set(re.findall(
                r"\b(?:six|seven|eight|nine|ten|noon|midnight|\d{1,2}(?::\d{2})?)\b",
                verified_content.casefold()))
            verifier = sorted({str(agent.s.node(r)["attrs"].get("verifier") or "independent source")
                               for _, r in verified})
            if requested and verified_times and not requested.intersection(verified_times):
                req, obs = sorted(requested)[0], sorted(verified_times)[0]
                return (f"Independent verification from {', '.join(verifier)} records {obs}, not {req}; scheduling around {req} is not supported.",
                        "persistent_decision_rejects_independently_verified_mismatch",
                        [p for p, _ in verified])
            if requested:
                surface = (f"Independent verification from {', '.join(verifier)} records {verified_content}. Planning around this departure is supported by that observation; the earlier speaker's statement remains an attributed report.")
            else:
                surface = (f"Independent verification from {', '.join(verifier)} records {verified_content}. The proposed plan is supported by that observation; the earlier speaker's statement remains an attributed report.")
            return (surface,
                    "persistent_decision_from_independent_verification",
                    [p for p, _ in verified])
        if len(refuted_values) == 1:
            refuted_content = next(iter(refuted_values))
            verifier = sorted({str(agent.s.node(r)["attrs"].get("verifier") or "independent source")
                               for _, r in refuted})
            return (f"Independent verification from {', '.join(verifier)} refutes the retained claim ({refuted_content}); the proposed plan is not supported.",
                    "persistent_decision_rejects_independently_refuted_evidence",
                    [p for p, _ in refuted])
        trusted_contents = {(_content_for(agent, p)
                             or str(agent.s.node(p)["attrs"].get("content_surface") or ""))
                            for p in trusted_matches}
        trusted_contents.discard("")
        if len(trusted_contents) > 1:
            return ("I can't recommend a schedule: registered reports are conflicting, so the departure time is not established. Check the current timetable.",
                    "persistent_decision_withheld_conflicting_registered_reports",
                    trusted_matches)
        if len(trusted_contents) == 1:
            content = next(iter(trusted_contents))
            authority = str(agent.s.node(trusted_matches[0])["attrs"].get(
                "trusted_source_authority") or "the registered source")
            extract_times = lambda value: set(re.findall(
                r"\b(?:six|seven|eight|nine|ten|noon|midnight|\d{1,2}(?::\d{2})?)\b",
                value.casefold()))
            requested_times = extract_times(text)
            reported_times = extract_times(content)
            if requested_times and reported_times and not requested_times.intersection(reported_times):
                requested, reported = sorted(requested_times)[0], sorted(reported_times)[0]
                return (f"The registered {authority} report says {reported}, not {requested}, so this record does not support scheduling around {requested}.",
                        "persistent_decision_rejects_mismatched_registered_report",
                        trusted_matches)
            authorities = {str(agent.s.node(p)["attrs"].get(
                "trusted_source_authority") or "") for p in trusted_matches}
            if len(trusted_matches) > 1 and len(authorities) > 1:
                return ("I can't recommend a schedule: registered reports are conflicting, so the departure time is not established.",
                        "persistent_decision_withheld_conflicting_registered_reports",
                        trusted_matches)
            if requested_times:
                surface = (f"Based on {authority}'s registered report that {content}, planning around this departure is reasonable. This is a trusted source report, not independent verification of the real-world departure; recheck before leaving.")
            else:
                surface = (f"Based on {authority}'s registered report that {content}, the proposed plan is reasonable. This is a trusted source report, not independent verification of the real-world facts; recheck before acting.")
            return (surface,
                    "persistent_decision_qualified_registered_report",
                    trusted_matches)
        if len(unique_contents) == 1:
            content = next(iter(unique_contents))
            requested_times = set(re.findall(
                r"\b(?:six|seven|eight|nine|ten|noon|midnight|\d{1,2}(?::\d{2})?)\b",
                folded))
            if requested_times:
                surface = (f"I can't recommend scheduling from this record: “{content}” "
                           "is only retained as an attributed or unverified claim. Its truth "
                           "is not established here; check the timetable with a reliable source.")
            else:
                surface = (f"I can't recommend acting from this record: “{content}” "
                           "is only retained as an attributed or unverified claim. Its truth "
                           "is not established here; check the evidence with a reliable source.")
            return (surface,
                    "persistent_decision_withheld_unverified_evidence", matches)
    if re.search(r"\bwho\s+(?:reported|said|mentioned)\b", folded):
        candidates = {agent.s.node(p)["attrs"].get("holder") for p in reports}
        candidates.discard(None)
        if len(candidates) == 1:
            source = next(iter(candidates))
            inherited = [p for p in reports if
                         agent.s.node(p)["attrs"].get("source_binding")
                         in _INHERITED_SOURCE_BINDINGS]
            if inherited:
                answer = (f"The continuation most likely keeps {source} as the source, "
                          "based on the preceding clause. The subject was omitted, "
                          "so I can't rule out that the speaker said it. The reported "
                          "content is not independently verified.")
                basis = "persistent_inherited_reporter_retrieval_with_qualification"
            else:
                answer = (f"{source} reported it. That only records the source of the "
                          "claim; it does not establish the claim as true.")
                basis = "persistent_reporter_retrieval"
            return answer, basis, reports
    if re.search(r"\bwho\s+(?:doubts?|believes?|thinks?|denies?)\b", folded):
        requested = ("uncertainty" if re.search(r"\bdoubts?\b", folded) else
                     "belief" if re.search(r"\b(?:believes?|thinks?)\b", folded) else "denial")
        candidates = [p for p in attitudes
                      if agent.s.node(p)["attrs"].get("commitment") == requested]
        holders = {agent.s.node(p)["attrs"].get("holder") for p in candidates}
        holders.discard(None)
        if len(holders) == 1:
            name = next(iter(holders))
            matching = [p for p in candidates
                        if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                        == str(name).casefold()]
            report_chain = [r for p in matching for r in _reporters_for(agent, p, reports)]
            reporters = sorted({str(agent.s.node(r)["attrs"].get("holder") or "")
                                for r in report_chain
                                if agent.s.node(r)["attrs"].get("holder")})
            attribution = (f" as {', '.join(reporters)} reported" if reporters else
                           " in the retained conversation")
            return (f"{name} is the person whose {requested} is represented{attribution}. "
                    "This remains an attributed view.",
                    "persistent_holder_retrieval", matching + report_chain)
    what = re.search(r"\bwhat\s+does\s+([\w'-]+)\s+(doubt|believe|think|deny)\b", folded)
    if what:
        holder = what.group(1).casefold()
        requested = {"doubt": "uncertainty", "believe": "belief",
                     "think": "belief", "deny": "denial"}[what.group(2)]
        candidates = [p for p in attitudes
                      if str(agent.s.node(p)["attrs"].get("holder") or "").casefold() == holder
                      and agent.s.node(p)["attrs"].get("commitment") == requested]
        if len(candidates) == 1:
            # The question asks for the proposition immediately inside this
            # holder's attitude. Descending to the leaf would erase an inner
            # operator (e.g. Mara doubts that Dev denies P -> P).
            content = _immediate_content(agent, candidates[0])
            if content:
                return (f"The retained claim is: {content}. That is {holder.title()}'s "
                        "attributed view, not independent confirmation.",
                        "persistent_content_retrieval", candidates)
        if holder in {"he", "she", "they", "it", "him", "her", "them"}:
            topic_stop = {"what", "does", "did", "do", "he", "she", "they",
                          "it", "him", "her", "them", "doubt", "doubts",
                          "believe", "believes", "think", "thinks", "deny",
                          "denies", "about", "the", "a", "an", "that", "this"}
            topic = [token for token in re.findall(r"[\w’'-]+", folded)
                     if token not in topic_stop]
            ranked = []
            for proposition in attitudes:
                attrs = agent.s.node(proposition)["attrs"]
                if attrs.get("commitment") != requested:
                    continue
                content = _content_for(agent, proposition)
                score = _semantic_overlap(topic, re.findall(r"[\w’'-]+", content))
                if score >= 1:
                    ranked.append((proposition, content, score))
            if ranked:
                best = max(score for _, _, score in ranked)
                selected = [(p, content) for p, content, score in ranked
                            if score == best]
                by_holder = {}
                for proposition, content in selected:
                    name = str(agent.s.node(proposition)["attrs"].get("holder") or "")
                    if name:
                        by_holder.setdefault(name, []).append((proposition, content))
                if len(by_holder) == 1:
                    name, rows = next(iter(by_holder.items()))
                    content = rows[0][1]
                    return (f"The retained claim is: {content}. That is {name}'s "
                            "attributed view, not independent confirmation.",
                            "persistent_pronoun_resolved_uniquely",
                            [p for p, _ in rows])
                if len(by_holder) > 1:
                    names = sorted(by_holder)
                    joined = " or ".join(names)
                    return (f"I found {len(names)} matching people in the earlier "
                            f"conversation: {joined}. Who did you mean by "
                            f"‘{holder}’ in your question?",
                            "persistent_ambiguous_referent_clarification",
                            [p for rows in by_holder.values() for p, _ in rows])
    share = re.search(r"\bdoes\s+([\w'-]+)\s+share\b", folded)
    if share:
        holder = share.group(1).casefold()
        requested_word = "doubt" if "doubt" in folded else "belief" if "belief" in folded else ""
        requested = {"doubt": "uncertainty", "belief": "belief"}.get(requested_word)
        if requested:
            other_holders = {str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                             for p in attitudes
                             if agent.s.node(p)["attrs"].get("commitment") == requested}
            holder_claims = [p for p in attitudes
                             if str(agent.s.node(p)["attrs"].get("holder") or "").casefold() == holder
                             and agent.s.node(p)["attrs"].get("commitment") == requested]
            if not holder_claims and other_holders:
                names = sorted(other_holders)
                return (f"I have no retained statement that {holder.title()} shares that "
                        f"{requested_word}. The conversation only attributes it to "
                        f"{', '.join(names)}; I can't infer agreement.",
                        "persistent_missing_holder_evidence", attitudes)
    if re.search(r"\bwhen\b", folded) and re.search(r"\bactually\b", folded):
        nested_ids = {
            int(child.value)
            for parent in attributed
            for edge in ("attitude_content", "reports_content", "frames_content")
            for child in agent.inner.neighbours(parent, edge)
        }
        direct = [p for p in attributed
                  if agent.s.node(p)["attrs"].get("commitment") == "assertion"
                  and agent.s.node(p)["attrs"].get("frame_kind") == "assertion"
                  and int(p.value) not in nested_ids]
        if not direct:
            holders = sorted({str(agent.s.node(p)["attrs"].get("holder") or "")
                              for p in attitudes if agent.s.node(p)["attrs"].get("holder")})
            source = (", ".join(holders) if holders else "the speakers")
            return (f"I don't have an independently established time. The retained "
                    f"conversation only records attributed attitudes from {source}; "
                    "those do not establish when the event occurred.",
                    "persistent_fact_not_established", attitudes)
    return None


def _release_persistent_answer(agent, message, surface: str, basis: str,
                               evidence: list[Any], *, clarification=None):
    interpretation_id = agent.s.node(message)["attrs"].get(
        "communication_interpretation_id")
    plan = agent.s.add_node("PersistentConversationAnswerPlan", {
        "schema": "persistent_conversation_answer_plan.v1",
        "status": "selected",
        "basis": basis,
        "session_id": str(agent.s.node(agent.agent)["attrs"].get(
            "active_persistent_conversation_id") or "default"),
        "source_message_id": int(message.value),
        "evidence_count": len(evidence),
    })
    for proposition in evidence:
        agent.inner.add_edge_unchecked(plan, "based_on_persistent_proposition", proposition)
        for receipt in agent.inner.neighbours(
                proposition, "has_independent_verification_receipt"):
            if (agent.s.node(receipt).get("type")
                    == "IndependentDialogueVerificationReceipt"
                    and agent.s.node(receipt)["attrs"].get("status")
                    in {"verified", "refuted"}
                    and agent.s.node(receipt)["attrs"].get("origin")
                    == "authenticated_external_evidence_provider"):
                agent.inner.add_edge_unchecked(
                    plan, "based_on_independent_verification_receipt", receipt)
    if clarification is not None:
        agent.inner.add_edge_unchecked(
            plan, "resolves_persistent_clarification", clarification)
    if interpretation_id is not None and agent.s.has_node(interpretation_id):
        agent.inner.add_edge_unchecked(
            interpretation_id, "has_persistent_conversation_answer_plan", plan)
    agent.inner.add_edge_unchecked(message, "selected_persistent_answer_plan", plan)
    agent.inner.set_attr(message, "persistent_conversation_answer_plan_id", int(plan.value))
    agent.inner.set_attr(message, "communication_route", "persistent_conversation_graph")
    intent = ("ask" if basis == "persistent_ambiguous_referent_clarification"
              else "answer")
    agent._form_reply_intent_for_text(intent, surface)
    return agent._finish_turn_reply(message, surface, source="agent")


def _resolve_pending_persistent_clarification(agent, message):
    session_id = str(agent.s.node(agent.agent)["attrs"].get(
        "active_persistent_conversation_id") or "default")
    responders = set(agent.inner.neighbours(message, "sent_by"))
    if len(responders) != 1:
        return None
    text = str(agent.s.node(message)["attrs"].get("text") or "").strip()
    resolutions = []
    for clarification in agent.s.nodes("PersistentConversationClarification"):
        attrs = agent.s.node(clarification)["attrs"]
        if (attrs.get("status") != "pending"
                or attrs.get("session_id") != session_id):
            continue
        origin = list(agent.inner.neighbours(
            clarification, "requested_by_message"))
        if len(origin) != 1 or not responders.intersection(
                agent.inner.neighbours(origin[0], "sent_by")):
            continue
        try:
            candidates = json.loads(attrs.get("candidate_holders_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        mentioned = [name for name in candidates if re.search(
            rf"(?<!\w){re.escape(str(name))}(?!\w)", text, re.I)]
        if len(mentioned) != 1:
            continue
        name = mentioned[0]
        propositions = [p for p in agent.inner.neighbours(
            clarification, "candidate_persistent_proposition")
            if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
            == str(name).casefold()]
        if propositions:
            resolutions.append((clarification, name, propositions))
    if len(resolutions) != 1:
        return None
    clarification, name, propositions = resolutions[0]
    attrs = agent.s.node(clarification)["attrs"]
    operator = str(attrs.get("commitment") or "uncertainty")
    proposition = propositions[0]
    content = _content_for(agent, proposition)
    session_props = _session_propositions(agent, message)
    report_nodes = [p for p in session_props
                    if agent.s.node(p)["attrs"].get("predicate")
                    == "reported_speech"]
    source_chain = _reporters_for(agent, proposition, report_nodes)
    reporters = sorted({str(agent.s.node(p)["attrs"].get("holder") or "")
                        for p in source_chain
                        if agent.s.node(p)["attrs"].get("holder")})
    attribution = (f" as {', '.join(reporters)} reported" if reporters
                   else " in the retained conversation")
    status = "doubting" if operator == "uncertainty" else "believing"
    surface = (f"{name} is represented as {status} that {content}{attribution}. "
               "This is an attributed view, not independent confirmation.")
    agent.inner.set_attr(clarification, "status", "resolved")
    agent.inner.set_attr(clarification, "resolved_holder", name)
    agent.inner.set_attr(clarification, "resolved_by_message_id", int(message.value))
    return _release_persistent_answer(
        agent, message, surface, "persistent_clarification_resolution",
        propositions + source_chain, clarification=clarification)


def release_selected_answer(agent, message):
    """Release a source-linked answer or resolve a pending clarification."""
    resolved = _resolve_pending_persistent_clarification(agent, message)
    if resolved is not None:
        return resolved
    propositions = _session_propositions(agent, message)
    selected = _query_answer(agent, message, propositions)
    if selected is None:
        return None
    surface, basis, evidence = selected
    if basis == "persistent_ambiguous_referent_clarification":
        session_id = str(agent.s.node(agent.agent)["attrs"].get(
            "active_persistent_conversation_id") or "default")
        holders = sorted({str(agent.s.node(p)["attrs"].get("holder") or "")
                          for p in evidence
                          if agent.s.node(p)["attrs"].get("holder")})
        operators = {str(agent.s.node(p)["attrs"].get("commitment") or "")
                     for p in evidence}
        clarification = agent.s.add_node("PersistentConversationClarification", {
            "schema": "persistent_conversation_clarification.v1",
            "status": "pending", "session_id": session_id,
            "source_message_id": int(message.value),
            "original_question": str(agent.s.node(message)["attrs"].get("text") or ""),
            "candidate_holders_json": json.dumps(holders, ensure_ascii=False),
            "commitment": next(iter(operators)) if len(operators) == 1 else "",
        })
        agent.inner.add_edge_unchecked(
            clarification, "requested_by_message", message)
        for proposition in evidence:
            agent.inner.add_edge_unchecked(
                clarification, "candidate_persistent_proposition", proposition)
        surface = (f"I found {len(holders)} matching people in the earlier "
                   f"conversation: {' or '.join(holders)}. Who did you mean by "
                   "that pronoun?")
    return _release_persistent_answer(agent, message, surface, basis, evidence)


__all__ = ["active_session", "begin_session", "capture_turn",
           "record_independent_dialogue_verification",
           "register_trusted_dialogue_source", "release_selected_answer"]
