"""Mechanical conversation -> situation-model graph translation.

This module ONLY translates an inbound utterance into typed graph tokens
(SituationTurn / SituationEntity / SituationToken / SituationRole /
SituationClaimDraft / SituationQuery / SituationQueryFocus /
SituationReference).  All decisions -- reference resolution, claim admission,
correction supersession, query selection, clarification, unknown abstention and
reply text construction -- are graph rules in seeds/situation_conversation.json
executed by the Rust runtime.  The Python side contains no agent decision about
what to remember, answer, revise or ask.

The external linguistic parser (spaCy small English model + WordNet lexical
classes) is used as an I/O adapter: it supplies sentence/clause structure and
surface role spans.  Cue vocabulary (correction/prior/current/summary/self
markers and causal-force verbs) is held in the graph as Concept nodes with a
``cue_class`` attribute installed from the seed; the adapter only copies that
held lexical class onto each token.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from domains.persistent_conversation import active_session

_NLP = None
_WH_WORDS = {
    "who": "person", "whom": "person", "whose": "person",
    "what": "thing", "when": "time", "where": "place",
    "why": "reason", "how": "manner", "which": "selection",
}
_STOP_LEAD = {
    "the", "a", "an", "my", "our", "his", "her", "their", "its",
    "this", "that", "these", "those", "which", "what", "whose",
}
_TIME_PREPS = {"on", "at", "by", "in", "during"}
_PLACE_PREPS = {
    "to", "into", "behind", "at", "in", "inside", "on", "near", "from",
    "under", "over", "through", "across", "along", "outside", "above", "below",
}
_PERSON_PRONOUNS = {"he", "him", "his", "she", "her", "hers", "they", "them", "their"}
_THING_PRONOUNS = {"it", "its"}


def _nlp():
    global _NLP
    if _NLP is None:
        import spacy
        _NLP = spacy.load("en_core_web_sm")
    return _NLP


def warm_observation_resources(agent) -> dict:
    """Match the observation policy and report optional local resource readiness."""
    policies = list(agent.s.nodes("SituationObservationPolicy"))
    if len(policies) != 1 or agent.s.node(policies[0])["attrs"].get("enabled") != 1:
        return {"enabled": False}
    status = {"enabled": True, "parser": False, "wordnet": False}
    try:
        _nlp()
        status["parser"] = True
    except Exception as exc:
        # The observer reports translation failures on the inbound message.
        # A minimal deployment can still use the other conversation faculties.
        status["parser_error"] = type(exc).__name__
        return status
    try:
        from domains.dict_teacher import _wordnet
        status["wordnet"] = _wordnet() is not None
    except Exception as exc:
        status["wordnet_error"] = type(exc).__name__
    return status


def _root(doc):
    for token in doc:
        if token.dep_ == "ROOT":
            return token
    return doc[0] if len(doc) else None


@lru_cache(maxsize=4096)
def _lexname(lemma: str, pos: str = "v") -> str:
    try:
        from nltk.corpus import wordnet as wn
        syns = wn.synsets(str(lemma or "").lower(), pos=pos)
        return str(syns[0].lexname()) if syns else ""
    except Exception:
        return ""


@lru_cache(maxsize=4096)
def _is_person_noun(word: str) -> bool:
    try:
        from nltk.corpus import wordnet as wn
        for syn in wn.synsets(str(word or "").lower(), pos="n")[:3]:
            for path in syn.hypernym_paths():
                if any(node.name().startswith("person.n.01") for node in path):
                    return True
    except Exception:
        pass
    return False


def _is_comm(token) -> bool:
    return (token.pos_ in {"VERB", "AUX"}
            and _lexname(token.lemma_, "v") == "verb.communication")


def _cue_table(agent) -> dict[str, set[str]]:
    table: dict[str, set[str]] = {}
    try:
        nodes = list(agent.s.nodes("SituationCue"))
        if not nodes:
            try:
                from substrate.seed_loader import manifest_for
                agent.inner.load_seed_manifest(
                    manifest_for("situation_conversation_cues"), agent.agent)
                nodes = list(agent.s.nodes("SituationCue"))
            except Exception:
                nodes = []
        for node in nodes:
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            cls = attrs.get("cue_class")
            if not cls:
                continue
            form = str(attrs.get("form") or "").strip().lower()
            if form:
                table.setdefault(form, set()).add(str(cls))
    except Exception:
        pass
    return table


def _cues(token, table: dict[str, set[str]]) -> set[str]:
    forms = {str(token.text or "").lower(), str(token.lemma_ or "").lower()}
    out: set[str] = set()
    for form in forms:
        out.update(table.get(form, ()))
    return out


def _clean(text: str) -> str:
    return " ".join(re.findall(r"\d{1,2}:\d{2}(?::\d{2})?|[\w'’-]+", str(text or ""), re.UNICODE))


def _norm_key(text: str) -> str:
    words = re.findall(r"[\w'’-]+", str(text or "").lower(), re.UNICODE)
    while words and words[0] in _STOP_LEAD:
        words.pop(0)
    return " ".join(words)


def _cap(text: str) -> str:
    value = str(text or "").strip()
    return value[:1].upper() + value[1:] if value else value


def _display_from_tokens(tokens) -> str:
    return _clean(" ".join(t.text for t in tokens if not t.is_punct))


def _subtree_tokens(token) -> list:
    return sorted((t for t in token.subtree if not t.is_punct), key=lambda t: t.i)


def _np_tokens(doc, head) -> list:
    for chunk in doc.noun_chunks:
        if chunk.root.i == head.i:
            return [t for t in chunk if not t.is_punct]
    tokens = [t for t in _subtree_tokens(head)
              if t.dep_ not in {"relcl", "advcl", "ccomp", "xcomp"}]
    # A contrast appositive ("in the attic, not the cellar") is a separate
    # correction value, not part of the first noun phrase.
    neg = next((t for t in tokens
                if t.dep_ == "neg" or t.lower_ in {"not", "n't"}), None)
    if neg is not None:
        tokens = [t for t in tokens if t.i < neg.i]
    if tokens and tokens[0].i == head.i:
        return [head]
    return tokens or [head]


def _person_tokens_in(tokens) -> list:
    out = []
    for t in tokens:
        if t.pos_ != "PROPN":
            continue
        if t.ent_type_ in {"DATE", "TIME"}:
            continue
        if t.lower_ in {"monday", "tuesday", "wednesday", "thursday", "friday",
                        "saturday", "sunday", "january", "february", "march",
                        "april", "may", "june", "july", "august", "september",
                        "october", "november", "december"}:
            continue
        # A proper name in an appositive role of a human noun, a subject of a
        # reporting verb, or a name attached to a human noun ("a technician
        # named Elise") is a person mention.  Organization/place proper nouns
        # ("Elm Street", "Honeywell Bakehouse") fail these structural tests.
        head = t.head
        if t.dep_ == "appos" and _is_person_noun(head.lemma_.lower()):
            out.append(t)
        elif t.dep_ == "nsubj" and _is_comm(head):
            out.append(t)
        elif (t.dep_ == "oprd" and t.head.lemma_.lower() in {"name", "call"}
              and _is_person_noun(t.head.head.lemma_.lower())):
            out.append(t)
        elif t.dep_ in {"nsubj", "nsubjpass", "appos", "conj"} and any(
                a.lower_ in {"cousin", "volunteer", "manager", "cashier",
                             "coordinator", "treasurer", "technician", "owner",
                             "operator", "clerk", "worker", "friend", "neighbour",
                             "neighbor", "partner", "doctor", "teacher"}
                and _is_person_noun(a.lower_) for a in t.head.children):
            out.append(t)
    return out


def _is_third_person_pronoun(token) -> bool:
    return token.pos_ in {"PRON"} and token.lower_ in (_PERSON_PRONOUNS | _THING_PRONOUNS)


def _pronoun_kind(token) -> str:
    return "person" if token.lower_ in _PERSON_PRONOUNS else "thing"


def _pronoun_number(token) -> str:
    return "plur" if token.lower_ in {"they", "them", "their"} else "sing"


def _pronoun_gender(token) -> str:
    if token.lower_ in {"she", "her", "hers"}:
        return "female"
    if token.lower_ in {"he", "him", "his"}:
        return "male"
    if token.lower_ in _THING_PRONOUNS:
        return "neuter"
    return "unknown"


class _Parse:
    def __init__(self, agent, message, text, comp, session_node, session_id,
                 turn_seq, turn_node, cue_table):
        self.agent = agent.agent
        self.s = agent.s
        self.inner = agent.inner
        self.message = message
        self.message_id = int(message.value)
        self.text = str(text or "")
        self.comp = comp
        self.session = session_node
        self.session_id = session_id
        self.turn_seq = turn_seq
        self.turn = turn_node
        self.cues = cue_table
        self.tokens_by_segment: dict[str, dict[int, Any]] = {}
        self.entities: dict[str, Any] = {}
        self.refs: dict[tuple[int, str], Any] = {}
        self.drafts: list[Any] = []
        self.claim_order = 0
        self.query_order = 0
        self.global_base = turn_seq * 10000
        self._load_entities()

    def _load_entities(self):
        for node in self.s.nodes("SituationEntity"):
            if not self.s.has_node(node):
                continue
            attrs = self.s.node(node)["attrs"]
            if attrs.get("session_id") == self.session_id:
                self.entities[str(attrs.get("key") or "")] = node

    def _set(self, node, key, value):
        self.inner.set_attr(node, key, value)

    def _node(self, node_type, attrs):
        node = self.s.add_node(node_type, attrs)
        return node

    def _entity(self, key, head_key, surface, kind, is_person, global_order,
                top_level=False, number="sing"):
        key = str(key or "").strip().lower()
        if not key:
            return None
        node = self.entities.get(key)
        if node is None or not self.s.has_node(node):
            node = self._node("SituationEntity", {
                "schema": "situation_entity.v1",
                "session_id": self.session_id,
                "key": key,
                "head_key": str(head_key or key).lower(),
                "surface": str(surface or key),
                "kind": kind,
                "is_person": 1 if is_person else 0,
                "top_level_person": 1 if (is_person and top_level) else 0,
                "number": number,
                "first_global_order": int(global_order),
                "first_turn_sequence": int(self.turn_seq),
                "last_mention_turn_seq": int(self.turn_seq),
                "mention_count": 1,
            })
            self.entities[key] = node
            self.inner.add_edge_unchecked(self.agent, "situation_entity", node)
            self.inner.add_edge_unchecked(self.session, "situation_session_entity", node)
        else:
            attrs = self.s.node(node)["attrs"]
            self._set(node, "last_mention_turn_seq", int(self.turn_seq))
            self._set(node, "mention_count", int(attrs.get("mention_count") or 0) + 1)
            if top_level and is_person:
                self._set(node, "top_level_person", 1)
            if is_person and not attrs.get("is_person"):
                self._set(node, "is_person", 1)
                self._set(node, "kind", "person")
            if not attrs.get("head_key"):
                self._set(node, "head_key", str(head_key or key).lower())
            if surface and not attrs.get("surface"):
                self._set(node, "surface", str(surface))
        return node

    def _extract_entities(self, doc, token_nodes, top_level_person_tokens=()):
        base = self.global_base
        covered_i = set()
        # Person names first (their canonical key is the name, not the NP).
        person_tokens = []
        for t in doc:
            if t.pos_ != "PROPN" or t.i in covered_i:
                continue
            if self._token_is_person(t, top_level_person_tokens):
                person_tokens.append(t)
        for t in person_tokens:
            covered_i.add(t.i)
            self._entity(t.text.lower(), t.text.lower(), t.text, "person", True,
                         base + t.i, top_level=t.i in top_level_person_tokens)
        # Then ordinary noun chunks.
        for chunk in doc.noun_chunks:
            root = chunk.root
            if root.pos_ == "PRON" or root.lower_ in _WH_WORDS or root.pos_ == "DET":
                continue
            toks = [t for t in chunk if not t.is_punct]
            if any(t.i in covered_i for t in toks):
                continue
            if root.ent_type_ in {"DATE", "TIME"} or root.like_num:
                continue
            display = _display_from_tokens(toks)
            key = _norm_key(display)
            if not key:
                continue
            head_key = (root.lemma_.lower() if root.pos_ == "NOUN" and root.lemma_ else root.text.lower())
            kind = "place" if root.ent_type_ in {"GPE", "LOC", "FAC"} else "object"
            number = (root.morph.get("Number") or [""])[0].lower() or "sing"
            self._entity(key, head_key, display, kind, False, base + root.i,
                         top_level=False, number="plur" if number == "plur" else "sing")

    def _token_is_person(self, token, top_level_person_tokens=()) -> bool:
        if token.pos_ != "PROPN":
            return False
        if token.lower_ in {"monday", "tuesday", "wednesday", "thursday", "friday",
                            "saturday", "sunday", "january", "february", "march",
                            "april", "may", "june", "july", "august", "september",
                            "october", "november", "december"}:
            return False
        if token.ent_type_ in {"DATE", "TIME"}:
            return False
        head = token.head
        if token.i in top_level_person_tokens:
            return True
        if token.dep_ == "appos" and _is_person_noun(head.lemma_.lower()):
            return True
        if token.dep_ in {"nsubj", "nsubjpass"} and _is_comm(head):
            return True
        if (token.dep_ == "oprd" and token.head.lemma_.lower() in {"name", "call"}
                and _is_person_noun(token.head.head.lemma_.lower())):
            return True
        return False

    def _make_tokens(self, doc, segment_key: str):
        base = self.global_base
        out = {}
        for token in doc:
            if token.is_space:
                continue
            classes = sorted(_cues(token, self.cues))
            lex = _lexname(token.lemma_, "v") if token.pos_ in {"VERB", "AUX"} else (
                _lexname(token.lemma_, "n") if token.pos_ in {"NOUN", "PROPN"} else "")
            person = (token.morph.get("Person") or [""])[0]
            number = (token.morph.get("Number") or [""])[0].lower()
            nominal = _display_from_tokens(_np_tokens(doc, token)) if token.dep_ == 'pobj' else ''
            attrs = {
                "schema": "situation_token.v1",
                "session_id": self.session_id,
                "message_id": self.message_id,
                "lower": token.text.lower(),
                "surface": token.text,
                "lemma": token.lemma_.lower(),
                "pos": token.pos_,
                "dep": token.dep_,
                "head_lemma": token.head.lemma_.lower(),
                "tag": token.tag_,
                "is_digit": int(token.is_digit),
                "has_subject": int(any(c.dep_ in {"nsubj", "nsubjpass", "csubj"}
                                       for c in token.children)),
                "nominal_key": _norm_key(nominal),
                "nominal_surface": nominal,
                "place_preposition": token.head.lower_ if nominal and token.head.lower_ in _PLACE_PREPS else '',
                "person": str(person),
                "number": number,
                "lexname": lex,
                "global_order": base + token.i,
                "is_punct": 1 if token.is_punct else 0,
            }
            if classes:
                attrs["cue_classes"] = ",".join(classes)
                for cls in classes:
                    attrs[f"cue_{cls}"] = 1
            node = self._node("SituationToken", attrs)
            out[token.i] = node
            self.inner.add_edge_unchecked(self.turn, "situation_token", node)
        self.tokens_by_segment[segment_key] = out
        self.global_base += max(1, len(doc)) + 2
        return out

    def _link_tokens(self, target, token_nodes, doc, token_indices=None):
        for i, node in token_nodes.items():
            if token_indices is not None and i not in token_indices:
                continue
            self.inner.add_edge_unchecked(target, "situation_token", node)

    def _add_role(self, target, role, display, value, head, prep, token_nodes=None):
        if not str(display or value or "").strip():
            return None
        node = self._node("SituationRole", {
            "schema": "situation_role.v1",
            "session_id": self.session_id,
            "message_id": self.message_id,
            "role": str(role),
            "display": _clean(display),
            "value": str(value or "").strip().lower(),
            "head": str(head or "").strip().lower(),
            "prep": str(prep or "").strip().lower(),
        })
        self.inner.add_edge_unchecked(target, "situation_role", node)
        return node

    def _reference(self, target, token, role, context: dict):
        key = (self.global_base + token.i, role)
        existing = self.refs.get(key)
        if existing is not None:
            if target is not None:
                self.inner.add_edge_unchecked(target, "situation_owner_reference", existing)
            return existing
        ref = self._node("SituationReference", {
            "schema": "situation_reference.v1",
            "session_id": self.session_id,
            "message_id": self.message_id,
            "turn_sequence": int(self.turn_seq),
            "global_order": int(self.global_base + token.i),
            "form": token.text,
            "lower": token.lower_,
            "pronoun_kind": _pronoun_kind(token),
            "number": _pronoun_number(token),
            "gender": _pronoun_gender(token),
            "role": str(role),
            "resolution_status": None,
            "context_subject_key": str(context.get("subject_key") or ""),
            "context_subject_head": str(context.get("subject_head") or ""),
            "context_predicate_key": str(context.get("predicate_key") or ""),
            "context_object_key": str(context.get("object_key") or ""),
            "context_source_key": str(context.get("source_key") or ""),
            "object_reference": int(token.dep_ in {'dobj', 'obj'}),
            "context_predicate_surface": str(context.get("predicate_surface") or ""),
            "context_topic_key": str(context.get("topic_key") or ""),
            "context_topic_head": str(context.get("topic_head") or ""),
            "context_from_statement": 1 if context.get("context_from_statement") else 0,
        })
        self.refs[key] = ref
        self.inner.add_edge_unchecked(self.agent, "situation_reference", ref)
        self.inner.add_edge_unchecked(self.session, "situation_session_reference", ref)
        self.inner.add_edge_unchecked(self.turn, "situation_turn_reference", ref)
        if target is not None:
            self.inner.add_edge_unchecked(target, "situation_owner_reference", ref)
        return ref

    # ------------------------------------------------------------------ #
    #  clause extraction
    # ------------------------------------------------------------------ #
    def _np_info(self, doc, head_token):
        if head_token is None:
            return None
        toks = _np_tokens(doc, head_token)
        display = _display_from_tokens(toks)
        # A named person inside a role NP ("a technician named Elise", "my
        # cousin Lena") supplies the canonical person key while the display
        # keeps the full role phrase.
        span = _subtree_tokens(head_token)
        # A contrast appositive is outside the named participant's span,
        # even when the dependency parser attaches it to the same head.
        boundary = next((t.i for t in span if t.dep_ == 'neg' and t.i > head_token.i), None)
        if boundary is not None:
            span = [t for t in span if t.i < boundary]
        persons = [t for t in span
                   if self._token_is_person(t)]
        if persons:
            p = persons[0]
            key = p.text.lower()
            head = p.text.lower()
            display = _display_from_tokens(span)
        else:
            key = _norm_key(display)
            head = (head_token.lemma_.lower()
                    if head_token.pos_ == "NOUN" and head_token.lemma_
                    else head_token.text.lower())
        return {"tokens": toks, "display": display, "key": key,
                "head": head, "root": head_token, "persons": persons}

    def _clause_info(self, doc, pred_token, *, query=False, inherited_reason=None):
        if pred_token is None:
            return {}
        pred = pred_token
        # In a "Why did the sale move?" parse spaCy can tag the root as NOUN;
        # the auxiliary still makes it the finite predicate of the clause.
        if pred.pos_ == "NOUN" and any(c.dep_ == "aux" for c in pred.children):
            pred_is_noun_verb = True
        else:
            pred_is_noun_verb = False
        subjects = [c for c in pred.children if c.dep_ in {"nsubj", "nsubjpass", "csubj"}]
        subject_tok = next(iter(subjects), None)
        # In an inverted question with a stranded preposition the parser
        # sometimes attaches both the fronted wh-word and the overt subject
        # as nsubj. Retain the nominal between the auxiliary and predicate.
        if (query and len(subjects) == 2 and subjects[0].lower_ in _WH_WORDS
                and subjects[1].pos_ in {"NOUN", "PROPN"}
                and any(c.dep_ == "aux" and subjects[0].i < c.i < subjects[1].i < pred.i
                        for c in pred.children)):
            subject_tok = subjects[1]
        if subject_tok is None and pred_is_noun_verb:
            subject_tok = next((c for c in pred.subtree
                                if c.dep_ in {"compound", "nmod"}
                                and c.pos_ in {"NOUN", "PROPN"}), None)
        acomp = next((c for c in pred.children if c.dep_ == "acomp"), None)
        attr = next((c for c in pred.children if c.dep_ in {"attr", "oprd"}), None)
        dobj = next((c for c in pred.children if c.dep_ in {"dobj", "obj"}), None)
        indirect = next((c for c in pred.children if c.dep_ in {"iobj", "dative"}), None)
        recipient = indirect
        if indirect is not None and indirect.pos_ in {"ADP", "PART"}:
            recipient = next((c for c in indirect.children if c.dep_ == "pobj"), None)
        elif dobj is None and indirect is not None:
            dobj, recipient = indirect, None
        # The parser alternates between nominal adverbial and direct object
        # for the same temporal measure, even across tenses of one verb.
        temporal_nominals = [c for c in pred.children
                             if c.dep_ in {"npadvmod", "dobj", "obj"}
                             and c.ent_type_ in {"DATE", "TIME"}
                             # Exclude the rejected tail in “Sunday, not Saturday”.
                             and not any(t.dep_ == "neg" and doc[t.i - 1].text == ","
                                         for t in doc[pred.i + 1:c.i])]
        if dobj in temporal_nominals:
            dobj = None
        # Auxiliary / modal group in token order (exclude do-support).
        aux_children = sorted((c for c in pred.children
                               if c.dep_ in {"aux", "auxpass"}),
                              key=lambda t: t.i)
        aux_texts = [c.text.lower() for c in aux_children
                     if c.lemma_.lower() not in {"do", "does", "did", "to"}]
        aux_lemmas = {c.lemma_.lower() for c in aux_children}
        # A comma-delimited contrast can attach directly to the verb too
        # ("was cut on Sunday, not Saturday"). Keep that tail distinct.
        predicate_negations = {c.i for head in (pred, *aux_children) for c in head.children
                               if c.dep_ == "neg" and not (
                                   c.i > pred.i and doc[c.i - 1].text == ",")}
        negated = bool(predicate_negations)
        pred_lexname = _lexname(pred.lemma_, "v") if pred.pos_ in {"VERB", "AUX"} else ""
        is_copula = pred.pos_ == "AUX" or (pred.lemma_.lower() == "be" and pred.pos_ == "AUX")

        subject = None
        subject_pronoun = None
        personal_subject = ""
        wh_subject = False
        if subject_tok is not None:
            if subject_tok.pos_ == "PRON" and subject_tok.lower_ in _WH_WORDS:
                wh_subject = True
            elif subject_tok.pos_ == "PRON" and subject_tok.lower_ in (
                    _PERSON_PRONOUNS | _THING_PRONOUNS):
                subject_pronoun = subject_tok
            elif subject_tok.pos_ == "PRON" and subject_tok.lower_ in {"i", "we", "you"}:
                personal_subject = subject_tok.lower_
            else:
                subject = self._np_info(doc, subject_tok)

        object_info = None
        object_pronoun = None
        obj_tok = attr or dobj
        if obj_tok is not None:
            if obj_tok.pos_ == "PRON" and obj_tok.lower_ in (
                    _PERSON_PRONOUNS | _THING_PRONOUNS):
                object_pronoun = obj_tok
            else:
                object_info = self._np_info(doc, obj_tok)

        # For an xcomp effect clause with no subject ("forced her to move the
        # sale"), the direct object is the affected theme -> subject slot.
        if subject is None and subject_pronoun is None and object_info is not None and not query:
            subject = object_info
            object_info = None
            dobj = None

        predicate_key = ""
        predicate_surface = ""
        predicate_display = ""
        if is_copula:
            if attr is not None:
                predicate_key = "be"
                predicate_surface = "be"
                predicate_display = pred.text.lower()
            elif acomp is not None:
                predicate_key = (acomp.lemma_.lower() if acomp.lemma_ else acomp.text.lower())
                predicate_surface = acomp.text.lower()
                predicate_display = f"{pred.text.lower()} {acomp.text.lower()}"
            else:
                predicate_key = "be"
                predicate_surface = "be"
                predicate_display = pred.text.lower()
        elif pred_is_noun_verb:
            predicate_key = pred.text.lower()
            predicate_surface = pred.text.lower()
            predicate_display = pred.text.lower()
        else:
            if acomp is not None:
                predicate_key = (acomp.lemma_.lower() if acomp.lemma_ else acomp.text.lower())
                predicate_surface = acomp.text.lower()
                core = f"{pred.text.lower()} {acomp.text.lower()}"
            else:
                predicate_key = pred.lemma_.lower() if pred.lemma_ else pred.text.lower()
                predicate_surface = pred.text.lower()
                core = pred.text.lower()
            predicate_display = " ".join(aux_texts + [core]).strip()
        if negated:
            # Render the negative after the finite verb, including do-support.
            if aux_children and not (is_copula or pred_is_noun_verb):
                predicate_display = " ".join([aux_children[0].text.lower(), "not",
                    *(a.text.lower() for a in aux_children[1:]), core])
            elif is_copula:
                finite, space, rest = predicate_display.partition(" ")
                predicate_display = finite + " not" + space + rest
            else:
                predicate_display = "not " + predicate_display

        info = {
            "predicate_key": predicate_key,
            "predicate_surface": predicate_surface,
            "predicate_display": predicate_display,
            "predicate_lemma": pred.lemma_.lower() if pred.lemma_ else pred.text.lower(),
            "predicate_lexname": pred_lexname,
            "passive": int(any(c.dep_ == 'auxpass' for c in aux_children)),
            "indirect_prep": (indirect.lower_ if indirect is not None
                              and indirect.pos_ == 'ADP' and recipient is not None else ''),
            "indirect": self._np_info(doc, recipient) if recipient is not None else None,
            "negated": 1 if negated else 0,
            "subject": subject,
            "subject_pronoun": subject_pronoun,
            "personal_subject": personal_subject,
            "wh_subject": wh_subject,
            "object": object_info,
            "object_pronoun": object_pronoun,
            "acomp": acomp.text.lower() if acomp is not None else "",
            "aux_lemmas": aux_lemmas,
            "preps": [],
            "time_phrase": "", "time_value": "", "time_head": "",
            "place_phrase": "", "place_value": "", "place_head": "",
            "purpose_phrase": "", "purpose_value": "", "purpose_head": "",
            "reason_phrase": "", "reason_value": "",
            "condition_phrase": "", "condition_value": "",
            "instead_phrase": "", "instead_value": "",
            "contrast_value": "",
            "scheduled": 0,
        }
        if inherited_reason:
            info["reason_phrase"] = inherited_reason[0]
            info["reason_value"] = inherited_reason[1]

        # Prepositional roles on the predicate (and, for copula/polar queries,
        # on the subject too, e.g. "Is the sale still inside the bakery?").
        prep_sources = list(pred.children)
        # Preserve noun-attached complements separately from verb modifiers.
        # The graph decides whether they fill a participant role.
        if dobj is not None:
            for prep in dobj.children:
                if prep.dep_ == 'prep' and prep.lower_ in {'to', 'from'}:
                    head = next((t for t in prep.children if t.dep_ == 'pobj'), None)
                    if head is not None:
                        info['object_' + prep.lower_] = _display_from_tokens(_np_tokens(doc, head))
        if subject_tok is not None and (is_copula or query):
            prep_sources.extend(subject_tok.children)
        # A trailing date can attach to the venue noun instead of the
        # copula ("in the garden on Tuesday"). Keep the two PPs separate.
        if is_copula:
            for outer in tuple(prep_sources):
                if outer.dep_ != 'prep' or outer.lower_ not in _PLACE_PREPS:
                    continue
                for venue in outer.children:
                    if venue.dep_ != 'pobj' or venue.ent_type_ in {'DATE', 'TIME'}:
                        continue
                    prep_sources.extend(pp for pp in venue.children
                                        if pp.dep_ == 'prep' and pp.lower_ in _TIME_PREPS
                                        and any(obj.dep_ == 'pobj' and obj.ent_type_ in {'DATE', 'TIME'}
                                                for obj in pp.children))
        place_parts = []
        time_parts = []
        for child in sorted(prep_sources, key=lambda t: t.i):
            if child in temporal_nominals:
                display = _display_from_tokens(_np_tokens(doc, child))
                time_parts.append((child.i, "", display, _norm_key(display), child.lemma_.lower()))
                continue
            if child.dep_ not in {"prep", "agent"}:
                continue
            prep = child.lower_
            pobj = next((c for c in child.children if c.dep_ == "pobj"), None)
            if pobj is None:
                continue
            ptoks = _np_tokens(doc, pobj)
            pdisplay = _display_from_tokens(ptoks)
            pkey = _norm_key(pdisplay)
            phead = (pobj.lemma_.lower() if pobj.pos_ == "NOUN" and pobj.lemma_
                     else pobj.text.lower())
            subtree = _subtree_tokens(pobj)
            is_time = (prep in _TIME_PREPS and (
                pobj.ent_type_ in {"DATE", "TIME", "CARDINAL", "ORDINAL"}
                or any(t.ent_type_ in {"DATE", "TIME"} for t in (ptoks if is_copula else subtree))
                or pobj.like_num or prep == "during"))
            if is_time or (prep == "for" and pobj.ent_type_ in {"DATE", "TIME"}):
                time_parts.append((child.i, prep, pdisplay, pkey, phead))
                continue
            if prep == 'by' and info['passive']:
                info['passive_agent'] = pdisplay
                continue
            if prep == 'as':
                info['as_key'] = pkey
                info['as_phrase'] = f'as {pdisplay}'
            if prep == "for":
                info["purpose_phrase"] = f"for {pdisplay}".strip()
                info["purpose_value"] = pkey
                info["purpose_head"] = phead
                info["preps"].append(("purpose", f"for {pdisplay}", pkey, phead, prep))
                continue
            if prep in _PLACE_PREPS:
                if prep in {"from", "to"}:
                    info["oblique_" + prep] = pdisplay
                place_parts.append((child.i, prep, pdisplay, pkey, phead))
                continue
            info["preps"].append(("prep_" + prep, f"{prep} {pdisplay}", pkey, phead, prep))

        if time_parts:
            # Keep the first temporal modifier as the canonical time value;
            # other temporal phrases still appear in display order.
            first = time_parts[0]
            info["time_phrase"] = " ".join(f"{p} {d}".strip() for _, p, d, _, _ in time_parts)
            info["time_value"] = first[3]
            info["time_head"] = first[4]
            info["preps"].append(("time", info["time_phrase"], first[3], first[4], first[1]))
        if place_parts:
            info["place_phrase"] = " ".join(f"{p} {d}".strip() for _, p, d, _, _ in place_parts)
            info["place_value"] = place_parts[0][3]
            info["place_head"] = place_parts[0][4]
            info["preps"].append(("place", info["place_phrase"], place_parts[0][3],
                                  place_parts[0][4], place_parts[0][1]))

        # "instead of six" comparison phrase.
        for tok in doc:
            if tok.lower_ == "instead":
                of_tok = next((t for t in doc if t.i > tok.i and t.lower_ == "of"), None)
                if of_tok is None:
                    continue
                pobj = next((c for c in of_tok.children if c.dep_ == "pobj"), None)
                if pobj is None:
                    pobj = next((t for t in doc if t.i > of_tok.i and t.pos_ in {"NUM", "NOUN", "PROPN"}), None)
                if pobj is None:
                    continue
                ptoks = _np_tokens(doc, pobj)
                pdisplay = _display_from_tokens(ptoks)
                info["instead_phrase"] = f"instead of {pdisplay}".strip()
                info["instead_value"] = _norm_key(pdisplay)
                break

        # "not X" contrast (correction): find a negation token inside the
        # predicate subtree and the next content phrase after it.
        subtree = sorted((t for t in pred.subtree if not t.is_punct), key=lambda t: t.i)
        for idx, tok in enumerate(subtree):
            if tok.lower_ not in {"not", "n't"}:
                continue
            # Predicate negation is not the rejected tail in “X, not Y”.
            if tok.i in predicate_negations:
                continue
            # Only contrast tokens attached inside this clause (not a mark of
            # a separate concessive clause).
            if tok.head is pred or tok.head in subtree:
                for nxt in subtree[idx + 1:]:
                    # A title-cased contrast can be tagged ADJ but still
                    # occupy the appositive slot of the same nominal head.
                    named_apposition = (nxt.dep_ == 'appos' and nxt.head == tok.head
                                        and nxt.is_title and nxt.i == tok.i + 1)
                    if (nxt.pos_ in {"NUM", "PROPN", "NOUN"} or named_apposition) and nxt.lower_ not in _STOP_LEAD:
                        ntoks = [t for t in _np_tokens(doc, nxt)
                                 if t.lower_ not in {"not", "n't"}]
                        ndisplay = _display_from_tokens(ntoks or [nxt])
                        info["contrast_value"] = _norm_key(ndisplay)
                        # In “is in the park, not the garden” the parser can
                        # attach the rejected nominal as a copular object.
                        # Its token belongs to the contrast span only.
                        if is_copula and obj_tok is not None and obj_tok in (ntoks or [nxt]):
                            info['object'] = None
                        break
            if info["contrast_value"]:
                break

        # Causal / conditional / concessive adverbial clauses.
        for child in pred.children:
            if child.dep_ != "advcl":
                continue
            mark = next((c for c in child.children if c.dep_ == "mark"), None)
            marker = (mark.lower_ if mark is not None else child.lower_)
            stoks = _subtree_tokens(child)
            sdisplay = _display_from_tokens(stoks)
            if marker in {"because", "since"}:
                phrase = sdisplay if sdisplay.startswith(marker) else f"{marker} {sdisplay}".strip()
                info["reason_phrase"] = phrase
                info["reason_value"] = _norm_key(sdisplay)
                # The causal clause is itself a claim event.
                info.setdefault("nested_clauses", []).append(child)
            elif marker == "until":
                phrase = sdisplay if sdisplay.startswith("until") else f"until {sdisplay}".strip()
                info["condition_phrase"] = phrase
                info["condition_value"] = _norm_key(sdisplay)

        # Future scheduled aspect: modal + explicit calendar/clock time.
        modal = bool(aux_lemmas & {"will", "would", "shall"})
        if modal and time_parts:
            info["scheduled"] = 1
        return info

    # ------------------------------------------------------------------ #
    #  statement drafting
    # ------------------------------------------------------------------ #
    def _source_from_subject(self, doc, pred_token, token_nodes, top_person_tokens):
        subject = next((c for c in pred_token.children
                        if c.dep_ in {"nsubj", "nsubjpass", "csubj"}), None)
        # The dependency parser attaches a shared grammatical subject only
        # to the head of a coordination. An explicit local subject wins.
        while subject is None and pred_token.dep_ == "conj" and pred_token.head.i < pred_token.i:
            pred_token = pred_token.head
            subject = next((c for c in pred_token.children
                            if c.dep_ in {"nsubj", "nsubjpass", "csubj"}), None)
        if subject is None:
            return {"key": "speaker", "display": "the speaker", "kind": "speaker",
                    "ref": None, "is_person": False}
        if subject.pos_ == "PRON":
            if subject.lower_ in {"i", "we", "you"}:
                return {"key": "speaker", "display": "the speaker",
                        "kind": "speaker", "ref": None, "is_person": False}
            if subject.lower_ in (_PERSON_PRONOUNS | _THING_PRONOUNS):
                return {"key": None, "display": "", "kind": "unresolved",
                        "ref_token": subject, "is_person": True}
        stoks = _subtree_tokens(subject)
        persons = [t for t in stoks if self._token_is_person(t, top_person_tokens)]
        if persons:
            p = persons[0]
            self._entity(p.text.lower(), p.text.lower(), p.text, "person", True,
                         self.global_base + p.i, top_level=True)
            self._mark_top_person(p, top_person_tokens)
            return {"key": p.text.lower(), "display": p.text, "kind": "person",
                    "ref": None, "is_person": True}
        np = self._np_info(doc, subject)
        display = np["display"] if np else _display_from_tokens(stoks)
        if display[:2] in {"A ", "An "}:
            display = display[0].lower() + display[1:]
        return {"key": _norm_key(display), "display": display,
                "kind": "document_or_other", "ref": None, "is_person": False}

    def _mark_top_person(self, token, top_person_tokens):
        if hasattr(top_person_tokens, "add"):
            top_person_tokens.add(token.i)

    def _emit_draft(self, doc, pred_token, token_nodes, source, clause_index,
                    reason_override=None, inherited=None):
        # Causal-force construction nested inside a reported clause:
        # "a broken oven forced her to move the sale ..." -> emit the effect
        # clause with the cause as its reason.
        if (pred_token.lemma_.lower() in {"force", "cause", "make", "allow", "enable"}
                and any(c.dep_ == "xcomp" for c in pred_token.children)):
            subj = next((c for c in pred_token.children
                         if c.dep_ in {"nsubj", "nsubjpass"}), None)
            cause_display = (_display_from_tokens(_np_tokens(doc, subj))
                             if subj is not None else "")
            reason = (f"because of {cause_display}".strip(),
                      _norm_key(cause_display))
            for xcomp in (c for c in pred_token.children if c.dep_ == "xcomp"):
                self._emit_draft(doc, xcomp, token_nodes, source, clause_index,
                                 reason_override=reason)
            return None
        info = self._clause_info(doc, pred_token, query=False,
                                 inherited_reason=reason_override)
        if not info:
            return None
        # skip first-person observation/meta clauses ("I haven't checked...")
        subj_pron = info.get("subject_pronoun")
        if (info.get("personal_subject") in {"i", "we"}
                or (subj_pron is not None and subj_pron.lower_ in {"i", "we"})):
            return None
        if reason_override is not None and pred_token.tag_ == "VB":
            lemma = pred_token.lemma_.lower() or pred_token.text.lower()
            past = lemma + ("d" if lemma.endswith("e") else "ed")
            info["predicate_display"] = info["predicate_display"].replace(
                pred_token.text.lower(), past)
        if source is None:
            source = {"key": "speaker", "display": "the speaker", "kind": "speaker",
                      "ref": None, "is_person": False}
        if source.get("key") is None and source.get("ref_token") is not None:
            # pronoun report source; resolved later by graph rules
            ref = self._reference(None, source["ref_token"], "report_source", info)
            source_ctx = {"key": None, "display": "", "kind": "unresolved",
                          "ref": ref, "is_person": True}
        else:
            source_ctx = {"key": source.get("key"), "display": source.get("display"),
                          "kind": source.get("kind") or "report",
                          "ref": source.get("ref"), "is_person": source.get("is_person")}
        subj = info.get("subject")
        subject_display = subj["display"] if subj else (
            info["subject_pronoun"].text if info.get("subject_pronoun") else "")
        subject_key = subj["key"] if subj else ""
        subject_head = subj["head"] if subj else ""
        obj = info.get("object")
        object_display = obj["display"] if obj else ""
        object_key = obj["key"] if obj else ""
        object_head = obj["head"] if obj else ""
        indirect = info.get("indirect") or {}
        if info.get("object_pronoun") is not None:
            object_display = info["object_pronoun"].text
        value_key = (info.get("time_value") or info.get("reason_value")
                     or info.get("place_value") or object_key
                     or info.get("purpose_value") or subject_key)
        # A causal-force effect with no explicit subject inherits the affected
        # object as subject (handled in _clause_info) and carries its reason.
        if not subject_display and object_display:
            subject_display, object_display = object_display, ""
            subject_key, object_key = object_key, ""
            subject_head, object_head = object_head, ""
        self.claim_order += 1
        clause_id = f"{self.session_id}:{self.message_id}:{clause_index}:{self.claim_order}"
        attrs = {
            "schema": "situation_claim_draft.v1",
            "session_id": self.session_id,
            "message_id": self.message_id,
            "turn_id": int(self.turn.value),
            "turn_sequence": int(self.turn_seq),
            "clause_index": int(clause_index),
            "clause_id": clause_id,
            "source_key": source_ctx["key"],
            "source_display": source_ctx["display"],
            "source_kind": source_ctx["kind"],
            "subject_display": subject_display,
            "subject_key": subject_key,
            "subject_head": subject_head,
            "object_display": object_display,
            "indirect_display": indirect.get("display", ""),
            "indirect_prep": info['indirect_prep'],
            "passive": info['passive'],
            "passive_agent": info.get('passive_agent', ''),
            "oblique_from": info.get("oblique_from", ""),
            "object_to": info.get('object_to', ''),
            "as_key": info.get('as_key', ''),
            "as_phrase": info.get('as_phrase', ''),
            "object_from": info.get('object_from', ''),
            "oblique_to": info.get("oblique_to", ""),
            "object_key": object_key,
            "object_head": object_head,
            "predicate_display": info["predicate_display"],
            "predicate_key": info["predicate_key"],
            "predicate_surface": info["predicate_surface"],
            "predicate_lemma": info["predicate_lemma"],
            "value_key": value_key,
            "time_value": info["time_value"],
            "time_phrase": info["time_phrase"],
            "place_value": info["place_value"],
            "place_phrase": info["place_phrase"],
            "reason_value": info["reason_value"],
            "reason_phrase": info["reason_phrase"],
            "condition_value": info["condition_value"],
            "condition_phrase": info["condition_phrase"],
            "purpose_value": info["purpose_value"],
            "purpose_phrase": info["purpose_phrase"],
            "instead_value": info["instead_value"],
            "instead_phrase": info["instead_phrase"],
            "contrast_value": info["contrast_value"],
            # Keep negation on the reporting verb separate from negation
            # inside its complement, including nested causal clauses.
            "report_negated": int(any(
                _is_comm(parent) and any(child.dep_ == "neg" for child in parent.children)
                for parent in pred_token.ancestors)),
            "polarity": "negated" if info["negated"] else "affirmed",
            "negated": int(info["negated"]),
            "state_aspect": "scheduled" if info["scheduled"] else "ongoing",
            "speaker_observed": 1 if (
                source_ctx.get("kind") == "speaker"
                and subj_pron is not None and subj_pron.lower_ == "i"
                and info.get("predicate_lexname") == "verb.perception"
                and not info["negated"]) else 0,
            "epistemic_status": (
                "attributed_not_verified"
                if source_ctx.get("kind") in {"person", "document_or_other", "unresolved"}
                else "speaker_asserted_not_verified"),
            "is_correction": None,
            "materialized": None,
        }
        draft = self._node("SituationClaimDraft", attrs)
        self.inner.add_edge_unchecked(self.agent, "situation_draft", draft)
        self.inner.add_edge_unchecked(self.session, "situation_session_draft", draft)
        self.inner.add_edge_unchecked(self.turn, "situation_turn_draft", draft)
        if source_ctx.get("ref") is not None:
            self.inner.add_edge_unchecked(draft, "situation_owner_reference", source_ctx["ref"])
        # Keep modifiers attached to a coordinated reporting verb local to
        # its own complement, even when both clauses share the same subject.
        scope = None
        if pred_token.dep_ == "ccomp":
            matrix = pred_token.head
            if matrix.dep_ == "conj" or any(c.dep_ == "conj" for c in matrix.children):
                scope = {t.i for t in matrix.subtree}
                for child in matrix.children:
                    if child.dep_ == "conj":
                        scope.difference_update(t.i for t in child.subtree)
        self._link_tokens(draft, token_nodes, doc, scope)
        # Roles with structured surface bindings.
        self._add_role(draft, "source", source_ctx.get("display"), source_ctx.get("key"),
                       source_ctx.get("key"), "", token_nodes)
        if subject_display:
            self._add_role(draft, "subject", subject_display, subject_key,
                           subject_head, "", token_nodes)
        if object_display:
            self._add_role(draft, "object", object_display, object_key,
                           object_head, "", token_nodes)
        if indirect:
            self._add_role(draft, "indirect_object", indirect['display'], indirect['key'],
                           indirect['head'], info['indirect_prep'], token_nodes)
        if info.get('passive_agent'):
            actor = info['passive_agent']
            self._add_role(draft, 'passive_agent', actor, _norm_key(actor),
                           _norm_key(actor), 'by', token_nodes)
        if info["time_phrase"]:
            self._add_role(draft, "time", info["time_phrase"], info["time_value"],
                           info["time_head"], info["time_phrase"].split()[0], token_nodes)
        if info["place_phrase"]:
            self._add_role(draft, "place", info["place_phrase"], info["place_value"],
                           info["place_head"], info["place_phrase"].split()[0], token_nodes)
        if info["reason_phrase"]:
            self._add_role(draft, "reason", info["reason_phrase"], info["reason_value"],
                           "", "", token_nodes)
        if info["condition_phrase"]:
            self._add_role(draft, "condition", info["condition_phrase"], info["condition_value"],
                           "", "", token_nodes)
        if info["purpose_phrase"]:
            self._add_role(draft, "purpose", info["purpose_phrase"], info["purpose_value"],
                           info["purpose_head"], "for", token_nodes)
        if info["instead_phrase"]:
            self._add_role(draft, "contrast", info["instead_phrase"], info["instead_value"],
                           "", "instead of", token_nodes)
        self.drafts.append(draft)
        # Nested causal clause -> its own source-linked claim draft.
        for nested in info.get("nested_clauses", []):
            self._emit_draft(doc, nested, token_nodes, source, clause_index,
                             reason_override=None, inherited=inherited)
        return draft

    def _top_verbs(self, doc):
        root = _root(doc)
        tops = []
        if root.pos_ in {"VERB", "AUX"}:
            tops = [root]
            changed = True
            while changed:
                changed = False
                for tok in doc:
                    if (tok not in tops and tok.pos_ == "VERB"
                            and tok.dep_ == "conj" and tok.head in tops):
                        tops.append(tok)
                        changed = True
        else:
            # A non-verb root (e.g. "Correction: someone said ...") exposes
            # only verbs whose ancestor path to the root contains no other
            # verb; nested ccomp/advcl clauses are reached from their matrix
            # verb, not treated as independent top-level clauses.
            for tok in doc:
                if tok.pos_ != "VERB":
                    continue
                anc = tok.head
                nested = False
                seen = set()
                while anc is not None and int(anc.i) != int(tok.i):
                    if int(anc.i) in seen:
                        break
                    seen.add(int(anc.i))
                    if anc.pos_ in {"VERB", "AUX"}:
                        nested = True
                        break
                    anc = anc.head
                if not nested:
                    tops.append(tok)
        return sorted(tops, key=lambda t: t.i)

    def _top_person_tokens(self, doc):
        out = set()
        for verb in self._top_verbs(doc):
            subj = next((c for c in verb.children
                         if c.dep_ in {"nsubj", "nsubjpass", "csubj"}), None)
            if subj is None:
                continue
            toks = _subtree_tokens(subj)
            human_subject = (
                (subj.pos_ == "NOUN" and _is_person_noun(subj.lemma_.lower()))
                or any(t.pos_ == "NOUN" and _is_person_noun(t.lemma_.lower())
                       for t in toks)
            )
            for t in toks:
                if t.pos_ != "PROPN" or t.ent_type_ in {"DATE", "TIME"}:
                    continue
                if self._token_is_person(t):
                    out.add(t.i)
                elif human_subject and t.dep_ in {"appos", "oprd"}:
                    out.add(t.i)
                elif human_subject and t.dep_ == "nsubj":
                    out.add(t.i)
        return out

    def _parse_statement_part(self, doc, token_nodes, segment_key):
        top_persons = self._top_person_tokens(doc)
        # Ensure person entities exist for all top-level person subjects.
        for t in doc:
            if t.i in top_persons:
                self._entity(t.text.lower(), t.text.lower(), t.text, "person", True,
                             self.global_base + t.i, top_level=True)
        intro_source = None
        for i, tok in enumerate(doc):
            if tok.lower_ != "according" or i + 1 >= len(doc):
                continue
            if doc[i + 1].lower_ != "to":
                continue
            to_tok = doc[i + 1]
            pobj = next((c for c in to_tok.children if c.dep_ == "pobj"), None)
            if pobj is None:
                pobj = next((t for t in doc[i + 2:] if t.pos_ in {"PROPN", "NOUN"}), None)
            if pobj is None:
                continue
            np = self._np_info(doc, pobj)
            persons = np.get("persons") or [] if np else []
            if persons:
                p = persons[0]
                self._entity(p.text.lower(), p.text.lower(), p.text, "person", True,
                             self.global_base + p.i, top_level=True)
                intro_source = {"key": p.text.lower(), "display": p.text,
                                "kind": "person", "ref": None, "is_person": True}
            else:
                intro_source = {"key": np["key"], "display": np["display"],
                                "kind": "document_or_other", "ref": None,
                                "is_person": False}
            break
        tops = self._top_verbs(doc)
        for verb in tops:
            if _is_comm(verb):
                source = self._source_from_subject(doc, verb, token_nodes, top_persons)
                contents = [c for c in verb.children if c.dep_ == "ccomp"]
                if contents:
                    for content in sorted(contents, key=lambda t: t.i):
                        if content.pos_ in {"VERB", "AUX"}:
                            self._emit_draft(doc, content, token_nodes, source,
                                             self.claim_order + 1)
                        elif content.pos_ == "NOUN":
                            self._emit_draft(doc, content, token_nodes, source,
                                             self.claim_order + 1)
                    continue
                # "Lena said X" without a ccomp is not drafted as a separate
                # world fact; its mention evidence still exists.
                continue
            # Causal-force construction: "a broken oven forced her to move ..."
            if (verb.lemma_.lower() in {"force", "cause", "make", "allow", "enable"}
                    and any(c.dep_ == "xcomp" for c in verb.children)):
                subj = next((c for c in verb.children
                             if c.dep_ in {"nsubj", "nsubjpass"}), None)
                cause_display = (_display_from_tokens(_np_tokens(doc, subj))
                                 if subj is not None else "")
                reason = (f"because of {cause_display}".strip(),
                          _norm_key(cause_display))
                for xcomp in [c for c in verb.children if c.dep_ == "xcomp"]:
                    self._emit_draft(doc, xcomp, token_nodes,
                                     {"key": "speaker", "display": "the speaker",
                                      "kind": "speaker", "ref": None, "is_person": False},
                                     self.claim_order + 1, reason_override=reason)
                continue
            # Ordinary asserted clause: the speaker is the source, not the
            # grammatical subject; an explicit "according to X" preface names
            # the source.
            source = intro_source or {
                "key": "speaker", "display": "the speaker",
                "kind": "speaker", "ref": None, "is_person": False}
            self._emit_draft(doc, verb, token_nodes, source, self.claim_order + 1)

    # ------------------------------------------------------------------ #
    #  question parsing
    # ------------------------------------------------------------------ #
    def _query_context(self, info):
        subj = info.get("subject")
        return {
            "subject_key": subj["key"] if subj else "",
            "subject_head": subj["head"] if subj else "",
            "predicate_key": info.get("predicate_key") or "",
            "predicate_surface": info.get("predicate_surface") or "",
            "topic_key": subj["key"] if subj else "",
            "topic_head": subj["head"] if subj else "",
        }

    def _parse_question_part(self, doc, token_nodes, segment_key, carry_context):
        wh_tokens = []
        for t in doc:
            low = t.text.lower()
            if low in _WH_WORDS:
                wh_tokens.append((t, _WH_WORDS[low]))
        is_polar = 0 if wh_tokens else 1
        focus_primary = wh_tokens[0][1] if wh_tokens else "polar"
        root = _root(doc)
        if root is None:
            return None
        if root.pos_ == "PUNCT" and len(doc) > 1:
            root = next((t for t in doc if not t.is_punct), root)
        report_root = root if _is_comm(root) else next(
            (t for t in doc if _is_comm(t) and t.dep_ in {"ROOT", "ccomp", "acl"}), None)
        content_info = None
        content_tok = None
        source = None
        had_context = bool(carry_context)
        context = dict(carry_context or {})
        if had_context:
            context["context_from_statement"] = 1
        # "Can you explain ..." is an explanation request, not a source report.
        subj_of_root = next((c for c in root.children
                             if c.dep_ in {"nsubj", "nsubjpass", "csubj"}), None)
        root_is_addressee_request = (
            report_root is not None and root is report_root
            and subj_of_root is not None and subj_of_root.pos_ == "PRON"
            and subj_of_root.lower_ in {"you", "i", "we"})
        root_subject_is_wh = (
            subj_of_root is not None and subj_of_root.pos_ == "PRON"
            and subj_of_root.text.lower() in _WH_WORDS)
        # In “Who does NAME say VERB ...?” the parser may label the
        # reporting verb an auxiliary, or attach both subjects to it.
        # Recover the embedded wh-clause independently of that attachment.
        # Adverbial modifiers belong to the embedded clause (e.g.
        # “originally borrowed”). Keep them when reparsing its surface.
        embedded_verb = next((t for t in doc[4:] if t.dep_ != 'advmod'), None)
        embedded_wh = (embedded_verb is not None and doc[0].tag_ == 'WP'
                       and doc[1].lemma_ == 'do'
                       and (doc[2].pos_ == 'PROPN' or (doc[2].pos_ == 'NOUN' and doc[2].is_title)
                            or doc[2].lower_ in _PERSON_PRONOUNS)
                       and doc[2].dep_ == 'nsubj' and _is_comm(doc[3])
                       and embedded_verb.pos_ == 'VERB'
                       and embedded_verb.tag_ in {'VBD', 'VBP', 'VBZ', 'VB', 'VBN'}
                       and not any(t.pos_ == 'PRON' and t.dep_ not in {'dobj', 'obj'}
                                   for t in doc[4:]))
        if embedded_wh:
            source = ({'kind': 'unresolved', 'ref_token': doc[2]}
                      if doc[2].lower_ in _PERSON_PRONOUNS else
                      {'key': doc[2].lower_, 'display': doc[2].text, 'kind': 'person'})
            embedded = _nlp()(doc[0].text + ' ' + doc[4:].text)
            content_tok = _root(embedded)
            content_info = self._clause_info(embedded, content_tok, query=True)
            # References must point into the original turn, not the shorter
            # parse with the reporting clause removed.
            pron = content_info.get('object_pronoun')
            if pron is not None and pron.i > 0:
                content_info['object_pronoun'] = doc[pron.i + 3]
        elif (report_root is not None and not root_is_addressee_request
                and not root_subject_is_wh):
            source = self._source_from_subject(doc, report_root, token_nodes, ())
            ccomp = next((c for c in report_root.children if c.dep_ == "ccomp"), None)
            if ccomp is not None:
                content_tok = ccomp
                content_info = self._clause_info(doc, ccomp, query=True)
            else:
                # "What did Lena say about the delivery van?" -> report root
                # with an about-phrase and no ccomp.
                about = next((c for c in report_root.children
                              if c.dep_ == "prep" and c.lower_ == "about"), None)
                if about is not None:
                    pobj = next((c for c in about.children if c.dep_ == "pobj"), None)
                    if pobj is not None:
                        np = self._np_info(doc, pobj)
                        content_info = {"topic_from_prep": np}
                if content_info is None:
                    # "What did she say before the correction?" -> report event
                    # question; keep the temporal/prep object as context.
                    content_info = {"predicate_key": report_root.lemma_.lower(),
                                    "predicate_surface": report_root.text.lower(),
                                    "predicate_display": report_root.text.lower()}
                    for prep in report_root.children:
                        if prep.dep_ != "prep":
                            continue
                        pobj = next((c for c in prep.children if c.dep_ == "pobj"), None)
                        if pobj is not None:
                            np = self._np_info(doc, pobj)
                            content_info["topic_from_prep"] = np
                            break
        elif root_is_addressee_request or root_subject_is_wh:
            ccomp = next((c for c in root.children if c.dep_ in {"ccomp", "xcomp"}), None)
            if ccomp is not None:
                content_tok = ccomp
                content_info = self._clause_info(doc, ccomp, query=True)
            else:
                content_info = self._clause_info(doc, root, query=True)
        else:
            content_tok = root
            content_info = self._clause_info(doc, root, query=True)
        if content_info is None:
            content_info = {}
        if not context:
            context = self._query_context(content_info)

        # Topic selection.
        topic = content_info.get("topic_from_prep")
        if topic is None:
            subj = content_info.get("subject")
            obj = content_info.get("object")
            wh_subject = content_info.get("wh_subject")
            subj_is_wh_noun = False
            if subj is not None:
                for t in subj.get("tokens") or []:
                    if t.text.lower() == "which":
                        subj_is_wh_noun = True
            if subj is not None and not wh_subject and not (
                    subj_is_wh_noun and obj is not None):
                topic = subj
            elif obj is not None:
                topic = obj
            elif subj is not None:
                topic = subj
        # Fallback: a prepositional object of the content clause when there is
        # no nominal subject/object ("What happened to the bread sale?").
        # A subject/object pronoun is resolved by graph rules, so it must not
        # be shadowed by a prepositional obligation ("before the correction").
        if (topic is None and content_tok is not None
                and content_info.get("subject_pronoun") is None
                and content_info.get("object_pronoun") is None):
            for child in content_tok.children:
                if child.dep_ == "prep":
                    pobj = next((c for c in child.children if c.dep_ == "pobj"), None)
                    if pobj is not None:
                        topic = self._np_info(pobj.doc, pobj)
                        break

        self.query_order += 1
        clause_id = f"{self.session_id}:{self.message_id}:q{self.query_order}"
        source_key = source.get("key") if source else None
        source_display = source.get("display") if source else ""
        source_kind = source.get("kind") if source else "none"
        attrs = {
            "schema": "situation_query.v1",
            "session_id": self.session_id,
            "message_id": self.message_id,
            "turn_id": int(self.turn.value),
            "turn_sequence": int(self.turn_seq),
            "query_order": int(self.query_order),
            "clause_id": clause_id,
            "is_polar": is_polar,
            "focus_primary": focus_primary,
            "grammatical_subject": (content_info.get('subject') or {}).get('key', ''),
            "grammatical_object": (content_info.get('object') or {}).get('key', ''),
            "time_value": content_info.get('time_value', ''),
            "time_phrase": content_info.get('time_phrase', ''),
            "place_value": content_info.get('place_value', ''),
            "place_phrase": content_info.get('place_phrase', ''),
            "object_to": content_info.get('object_to', ''),
            "as_key": content_info.get('as_key', ''),
            "object_from": content_info.get('object_from', ''),
            "indirect_display": (content_info.get('indirect') or {}).get('display', ''),
            "oblique_to": content_info.get('oblique_to', ''),
            "oblique_from": content_info.get('oblique_from', ''),
            "predicate_key": content_info.get("predicate_key") or "",
            "predicate_surface": content_info.get("predicate_surface") or "",
            "predicate_display": content_info.get("predicate_display") or "",
            "topic_key": topic["key"] if topic else None,
            "topic_head": topic["head"] if topic else None,
            "topic_display": topic["display"] if topic else None,
            "source_key": source_key,
            "source_display": source_display,
            "source_kind": source_kind,
            "context_subject_key": context.get("subject_key") or "",
            "context_subject_head": context.get("subject_head") or "",
            "context_predicate_key": context.get("predicate_key") or "",
            "context_predicate_surface": context.get("predicate_surface") or "",
            "context_topic_key": context.get("topic_key") or "",
            "context_topic_head": context.get("topic_head") or "",
            "reference_count": 0,
            "is_observation": None,
            "self_reference": None,
            "summary_request": None,
            "has_prior_cue": None,
            "has_current_cue": None,
            "has_correction_cue": None,
            "include_current": None,
            "include_prior": None,
            "references_settled": None,
            "clarification_pending": None,
            "clarification_fragment_emitted": None,
        }
        query = self._node("SituationQuery", attrs)
        self.inner.add_edge_unchecked(self.agent, "situation_query", query)
        self.inner.add_edge_unchecked(self.session, "situation_session_query", query)
        self.inner.add_edge_unchecked(self.turn, "situation_turn_query", query)
        self._link_tokens(query, token_nodes, doc)
        for wh_tok, kind in wh_tokens:
            focus = self._node("SituationQueryFocus", {
                "schema": "situation_query_focus.v1",
                "session_id": self.session_id,
                "kind": kind,
                "surface": wh_tok.text.lower(),
                "token_index": int(wh_tok.i),
            })
            self.inner.add_edge_unchecked(query, "situation_focus", focus)
        ref_count = 0
        source_ref_token = source.get("ref_token") if source else None
        # Report source pronoun reference.
        if source_ref_token is not None:
            self._reference(query, source_ref_token, "report_source",
                            dict(context, object_key=attrs['grammatical_object']))
            ref_count += 1
        # Content subject/object pronoun references (it -> topic; she in a
        # question about a reported clause -> source-style person reference).
        for pron_tok, role in (
                (content_info.get("subject_pronoun"), "report_source"
                 if content_info.get("subject_pronoun") is not None
                 and content_info.get("subject_pronoun").lower_ not in _THING_PRONOUNS
                 else "topic"),
                (content_info.get("object_pronoun"), "topic")):
            if pron_tok is None or not _is_third_person_pronoun(pron_tok):
                continue
            if pron_tok is source_ref_token:
                continue
            key = (self.global_base + pron_tok.i, role)
            if key in self.refs:
                continue
            ref = self._reference(query, pron_tok, role, dict(context, source_key=source_key))
            self.inner.add_edge_unchecked(ref, 'reference_query', query)
            ref_count += 1
        self._set(query, "reference_count", ref_count)
        # Query role bindings (subject/topic/time/place/etc).
        if topic is not None:
            self._add_role(query, "topic", topic["display"], topic["key"],
                           topic["head"], "", token_nodes)
        if content_info.get("time_phrase"):
            self._add_role(query, "time", content_info["time_phrase"],
                           content_info["time_value"], content_info["time_head"], "", token_nodes)
        if content_info.get("place_phrase"):
            self._add_role(query, "place", content_info["place_phrase"],
                           content_info["place_value"], content_info["place_head"], "", token_nodes)
        if content_info.get("reason_phrase"):
            self._add_role(query, "reason", content_info["reason_phrase"],
                           content_info["reason_value"], "", "", token_nodes)
        return query

    def _parse_context_doc(self, doc):
        tops = self._top_verbs(doc)
        if not tops:
            # A verbless fragment such as "Back to the parcel." carries no
            # predicate role; let the following question's own clause supply
            # its context.
            return {}
        verb = tops[0]
        if _is_comm(verb):
            source = self._source_from_subject(doc, verb, {}, ())
            ccomp = next((c for c in verb.children if c.dep_ == "ccomp"), None)
            if ccomp is not None:
                info = self._clause_info(doc, ccomp, query=True)
                # Also capture the pronoun source token into context so an
                # ambiguous question part can use it.
                ctx = self._query_context(info)
                if source and source.get("ref_token") is not None:
                    ctx["_source_ref_token"] = source["ref_token"]
                return ctx
        info = self._clause_info(doc, verb, query=True)
        return self._query_context(info)

    # ------------------------------------------------------------------ #
    #  top-level parse
    # ------------------------------------------------------------------ #
    def run(self):
        text = self.text.strip()
        if not text:
            return
        turn_is_question = ("?" in text
                            or str(getattr(self.comp, "kind", "") or "").lower() == "question")
        segments = [s.strip() for s in re.split(
            r"(?<=[.!?])\s+|\s*[—–]\s*|\s+--\s+", text) if s.strip()]
        carry_context: dict = {}
        seg_index = 0
        for segment in segments:
            doc0 = _nlp()(segment)
            parts = self._split_and_parts(doc0, segment) if turn_is_question else [segment]
            # A colon-headed list can be parsed as one matrix clause with
            # earlier entries embedded as ccomp. Preserve the header tokens
            # and parse each semicolon-delimited clause independently.
            if not turn_is_question and ':' in segment and ';' in segment:
                header, _, body = segment.partition(':')
                if (';' in body and ':' not in body and not any(t.is_quote for t in doc0)
                        and any(t.tag_ == 'VB' and t.lemma_ == 'remember'
                                and not any(c.dep_ == 'nsubj' for c in t.children)
                                for t in _nlp()(header))):
                    parts = [header + ':', *re.split(r'(?<=;)', body)]
            for part in parts:
                part = part.strip()
                if not part:
                    continue
                doc = _nlp()(part)
                seg_index += 1
                segment_key = f"{self.message_id}:{seg_index}"
                token_nodes = self._make_tokens(doc, segment_key)
                self._extract_entities(doc, token_nodes)
                if turn_is_question:
                    looks_q = self._looks_question(doc, part)
                    if not looks_q:
                        carry_context = self._parse_context_doc(doc)
                        # A complete reporting sentence before a question
                        # supplies both discourse context and its own clause.
                        if part.endswith(('.', '!')) and any(
                                v.dep_ == 'ROOT' and _is_comm(v)
                                and any(c.dep_ == 'nsubj' for c in v.children)
                                and any(c.dep_ == 'ccomp' for c in v.children)
                                for v in doc):
                            self._parse_statement_part(doc, token_nodes, segment_key)
                        continue
                    self._parse_question_part(doc, token_nodes, segment_key,
                                              carry_context)
                    carry_context = {}
                else:
                    self._parse_statement_part(doc, token_nodes, segment_key)

    def _looks_question(self, doc, text) -> bool:
        if "?" in text:
            return True
        return any(t.text.lower() in _WH_WORDS for t in doc)

    def _split_and_parts(self, doc, raw: str) -> list[str]:
        for tok in doc:
            if tok.i <= 0 or tok.lower_ not in {"and", "or"}:
                continue
            left = [t for t in doc if t.i < tok.i and not t.is_space]
            right = [t for t in doc if t.i > tok.i and not t.is_space]
            if not left or not right:
                continue
            # Inverted auxiliaries can precede a coordinated subject. The
            # conjunction joins nouns, not two independent questions.
            if (tok.dep_ == 'cc' and tok.head.dep_ in {'nsubj', 'nsubjpass'}
                    and any(t.dep_ == 'conj' and t.head == tok.head
                            and t.pos_ in {'NOUN', 'PROPN', 'PRON'} for t in right)):
                continue
            if not any(t.pos_ in {"AUX", "VERB"} for t in left):
                continue
            if not any(t.pos_ in {"AUX", "VERB"} for t in right):
                continue
            left_text = raw[:tok.idx].strip(" ,")
            right_text = raw[tok.idx + len(tok.text):].strip(" ,")
            if left_text and right_text:
                out = [left_text]
                # recursively split the right side if it contains another
                # finite clause conjunction.
                out.extend(self._split_and_parts(_nlp()(right_text), right_text))
                return out
        return [raw]


def observe_turn(agent, message, text, comprehension=None):
    """Translate one inbound turn into situation-model parse nodes."""
    try:
        if message is None or not agent.s.has_node(message):
            return None
        attrs = agent.s.node(message)["attrs"]
        if attrs.get("from") != "interlocutor":
            return None
        message_id = int(message.value)
        for node in agent.s.nodes("SituationTurn"):
            if not agent.s.has_node(node):
                continue
            na = agent.s.node(node)["attrs"]
            if int(na.get("message_id") or -1) == message_id:
                return None
        session = active_session(agent)
        session_id = str(agent.s.node(session)["attrs"].get("session_id") or "default")
        interaction_mode = "turn_compatible"
        iid = attrs.get("communication_interpretation_id")
        if iid is not None and agent.s.has_node(iid):
            interaction_mode = str(
                agent.s.node(iid)["attrs"].get("interaction_mode")
                or "turn_compatible")
        max_seq = 0
        for node in agent.s.nodes("SituationTurn"):
            if not agent.s.has_node(node):
                continue
            na = agent.s.node(node)["attrs"]
            if na.get("session_id") == session_id:
                try:
                    max_seq = max(max_seq, int(na.get("turn_sequence") or 0))
                except (TypeError, ValueError):
                    pass
                if na.get("is_latest"):
                    agent.inner.set_attr(node, "is_latest", 0)
        turn_seq = max_seq + 1
        is_question = ("?" in str(text or "")
                       or str(getattr(comprehension, "kind", "")
                              or attrs.get("comp_kind") or "").lower() == "question")
        turn = agent.s.add_node("SituationTurn", {
            "schema": "situation_turn.v1",
            "session_id": session_id,
            "message_id": message_id,
            "turn_sequence": int(turn_seq),
            "is_question": 1 if is_question else 0,
            "is_latest": 1,
            "speaker": str(attrs.get("speaker") or "interlocutor"),
            "interaction_mode": interaction_mode,
        })
        agent.inner.set_attr(turn, 'turn_id', int(turn.value))
        agent.inner.add_edge_unchecked(agent.agent, "situation_turn", turn)
        agent.inner.add_edge_unchecked(session, "situation_session_turn", turn)
        agent.inner.add_edge_unchecked(turn, "situation_turn_message", message)
        agent.inner.add_edge_unchecked(message, "has_situation_turn", turn)
        parser = _Parse(agent, message, text, comprehension, session, session_id,
                        turn_seq, turn, _cue_table(agent))
        parser.run()
        return turn
    except Exception as exc:  # translation failure stays local and inspectable
        try:
            agent.inner.set_attr(
                message, "situation_parse_error",
                f"{type(exc).__name__}: {str(exc)[:240]}")
        except Exception:
            pass
        return None
