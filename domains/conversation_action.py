"""conversation_action — HOST WIRING that turns comprehend_text's derived intent
into an ACT (mint a Goal + fire the agent's OWN faculty) or an ASK-BACK (a repair
first-pair-part about a comprehension gap), so the live converse loop no longer
just answers-or-acknowledges.

CLAUDE.md discipline: NO agent decision lives here. This module is the mechanical
translator between `comprehend_text.Comprehension` (the general front end, read
only) and the agent's held machinery:

  • ACT — `act_on_instruction`: mint a Goal node (graph-resident record that the
    instruction became a goal — the "action happened" evidence), then route to a
    HELD faculty by a small keyword registry (the same style as
    `world_adapter._QUESTION_LEADS` / `_IMPERATIVE_LEADS`, surface cues only):
      - a SELF-REPORT predicate about the self (describe/tell/report … your
        organisation / yourself / shape) → `reflective_faculty.reflect` over the
        real self-state → `world_adapter._surface_self_state` → PRODUCED prose
        (the agent's own production faculty; donkey=0);
      - a DESCRIBE predicate over an ATTACHED scene → the SELF-BUILT describe
        faculty (the agent's OWN authored comprehend_describe + communicate rules,
        `scripts/arc_self_report`) mints the describe-Goal and a produce-utterance
        subgoal per percept → the agent SELF-REPORTS via its language faculty;
      - anything else (a nav/manipulation predicate with no world, or a general
        predicate) → mint the Goal and report HONESTLY what it can/can't do — it
        does NOT fake an action it has no faculty/world for.

  • ASK-BACK — `ask_back`: a comprehension GAP (an untyped, by-position head the
    agent could not even POS-type, or an honest `path=="frontier"` dispatch) is
    turned into a repair FIRST-PAIR-PART: an outbound Message with a
    `clarification` speech act (the conversation seed's adjacency-pair vocabulary),
    `responds_to` the inbound, `expects_response`. The trouble source is the
    user's OWN word quoted back verbatim (other-initiated repair) — never a
    fabricated answer, never synthesized content for a by-position gap.

The CONTENT is always the agent's real graph state / produced speech; the WORDS
are the production grammar's or (for the repair template) an honest host template
quoting the real trouble source. WHICH faculty a predicate routes to is a
mechanical registry, not a decision over graph state.
"""
from __future__ import annotations

import re

from typing import Any, Optional

import substrate_rs as srs

from domains import reflective_faculty as _rf


def realize_frame_reply(agent, frame: dict, audience_snap=None, *, language="en"):
    """Mechanical bridge to the world adapter's active frame producer."""
    return agent._realize_frame_reply(frame, audience_snap, language=language)


def floor_holding_reply(register: str = "neutral") -> str:
    """Return a short register-shaped floor holder for a deep turn."""
    return {"formal": "Let me consider how that connects.",
            "casual": "Let me see how that connects.",
            "neutral": "Looking at how that connects."}.get(
                str(register), "Looking at how that connects.")


# --- SMOOTHING (mechanical connective-join over the agent's OWN produced pieces)
#
# The agent's substantive replies come out as one produced sentence PER item (a
# percept, a capability frame): "The grey thing stays. The yellow counter. The
# blue thing moves." That is choppy, not fluent. Smoothing is admissible world-
# adapter I/O: it JOINS the agent's own already-produced clauses with connectives
# (commas + a trailing "and") and an optional lead-in — it authors NO new content,
# only glue (the same class as the register-surface lead-ins the agent already
# uses). Register shapes the framing: formal -> an elaborated lead / restated
# subject; casual -> bare and terse; neutral -> a plain lead. Same content, register-
# shaped delivery — aligned with the terse-vs-explicit spectrum
# domains/audience_driven_production.py selects over (consumed read-only in spirit:
# richer/formal audience -> more elaborated, casual -> terser).

def _oxford(items: list[str]) -> str:
    """Join clauses with commas + a trailing 'and' (Oxford comma for 3+). Pure glue."""
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return items[0] + " and " + items[1]
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _declause(sentence: str) -> str:
    """Strip terminal sentence punctuation from a produced clause (mechanical)."""
    return (sentence or "").strip().rstrip(".!?").strip()


def _lower_article(core: str) -> str:
    """Lower-case a leading article so a clause reads mid-sentence ('The X' -> 'the X').
    Only touches a leading article — never mutates content words."""
    for art in ("The ", "A ", "An "):
        if core.startswith(art):
            return core[0].lower() + core[1:]
    return core


def _oxford_with_connectives(items: list[str], connectives: Optional[list] = None) -> str:
    """GENERALISED `_oxford`: join ``items`` with a comma, using the
    RELATION-APPROPRIATE connective at a juncture where ``connectives[i]``
    (the join BEFORE ``items[i]``) is set, and falling back to the plain
    Oxford "and" convention (intermediate junctures get a bare comma, the
    FINAL juncture gets ", and " / " and ") everywhere else — i.e. this is
    `_oxford` itself when every entry of ``connectives`` is falsy (proof:
    with `conn` always None the branch below always takes the `elif`/`else`
    arms, reproducing `_oxford`'s own join exactly). The connective WORD is
    never chosen here — it is read from whatever the caller already decided
    (a held graph rule's output, or nothing); this only glues."""
    n = len(items)
    if n == 0:
        return ""
    if n == 1:
        return items[0]
    conns = list(connectives) if connectives is not None else [None] * n
    out = items[0]
    for i in range(1, n):
        conn = conns[i] if i < len(conns) else None
        if conn:
            out += ", " + conn + " " + items[i]
        elif i == n - 1:
            out += (", and " if n >= 3 else " and ") + items[i]
        else:
            out += ", " + items[i]
    return out


def smooth_scene_prose(clauses: list[str], register: str = "neutral",
                       connectives: Optional[list] = None,
                       elide_leading: Optional[list] = None,
                       elide_trailing: Optional[list] = None) -> str:
    """Join per-percept produced sentences into ONE connected sentence. Register:
    formal -> elaborated lead ('I observe ...'); casual -> bare (terser, no lead);
    neutral -> plain lead ('I see ...'). Oxford-joined by default; a single clause
    is returned verbatim (with a lead for non-casual). Mechanical — the clauses
    are the agent's own.

    THREE OPTIONAL fluency parameters, each a list PARALLEL to ``clauses``
    (index i describes clause i), read from held graph decisions upstream
    (e.g. domains.recount_faculty.recount_report reading seeds/recount_
    fluency.json's rule output) — this function makes NO decision about
    which relation gets which connective or which mention is a repeat; it
    only reads the caller's answer and performs the mechanical surgery:
      * ``connectives[i]``: the connective word to join clause i-1 -> clause i
        with (e.g. "then"), instead of the plain Oxford default ("and"/comma).
      * ``elide_leading[i]``: how many LEADING words of clause i's own
        ALREADY-PRODUCED text to drop (a repeated subject NP) — never applied
        to clause 0 (there is no antecedent to elide against).
      * ``elide_trailing[i]``: an optional (n_words, pronoun) pair — drop the
        LAST n_words of clause i's text and splice in ``pronoun`` (a repeated
        object NP -> a pronoun).
    All three default to None, in which case this function's output is BYTE-
    IDENTICAL to its pre-fluency behaviour (see `_oxford_with_connectives`'s
    own equivalence note; the elision/pronoun steps are no-ops when their
    list is absent). Existing callers (scripts/arc_self_report.py,
    domains/conversation_action._act_describe_scene) pass none of these and
    are therefore unaffected."""
    kept = [(i, c) for i, c in enumerate(clauses) if _declause(c)]
    if not kept:
        return ""
    n = len(clauses)
    conns = list(connectives) if connectives is not None else [None] * n
    leads = list(elide_leading) if elide_leading is not None else [0] * n
    trails = list(elide_trailing) if elide_trailing is not None else [None] * n
    pieces: list[str] = []
    piece_conns: list = []
    for pos, (i, raw) in enumerate(kept):
        words = _declause(raw).split(" ")
        k = leads[i] if i < len(leads) else 0
        elided = bool(pos > 0 and k and k < len(words))
        if elided:
            # a repeated subject NP the agent's OWN rule flagged — drop the
            # LEADING words `prod.produce` actually used for that role's NP
            # (see recount_faculty._np_word_count_from_production); the
            # remaining words were never sentence-initial in the original
            # produced clause, so they are already correctly cased.
            words = words[k:]
        else:
            core2 = " ".join(words)
            if not (pos == 0 and register == "casual"):
                core2 = _lower_article(core2)
            words = core2.split(" ")
        pron = trails[i] if i < len(trails) else None
        if pron:
            drop_n, pronoun = pron
            if drop_n and 0 < drop_n < len(words):
                # a repeated object NP the agent's OWN rule flagged — drop
                # the TRAILING words that NP used and splice in the held
                # pronoun surface (also a grounded LexEntry — see
                # recount_faculty.project_read_scene's RecountVocabulary
                # bridging — even though the splice itself is glue, not a
                # fresh `prod.produce` call: the pronoun WORD is held data,
                # never a Python literal choosing it).
                words = words[:-drop_n] + [pronoun]
        pieces.append(" ".join(words))
        piece_conns.append(conns[i] if i < len(conns) else None)
    body = _oxford_with_connectives(pieces, piece_conns)
    if register == "casual":
        return body + "."
    lead = "I observe" if register == "formal" else "I see"
    return lead + " " + body + "."


def smooth_first_person(clauses: list[str], register: str = "neutral") -> str:
    """Join first-person produced clauses ('I modify the rule.', 'I hold the rule.')
    into ONE connected sentence. A single clause is returned verbatim. When every
    clause shares the 'I ' subject: casual/neutral collapse it once and Oxford-join the
    predicates ('I modify the rule, hold the rule, and hold the term.'); formal restates
    the subject per predicate, connected with semicolons ('I modify the rule; I hold the
    rule; ...') — more elaborated, still one flowing sentence. Mechanical join."""
    cores = [_declause(c) for c in clauses if _declause(c)]
    if not cores:
        return ""
    if len(cores) == 1:
        return cores[0] + "."
    if all(c.startswith("I ") for c in cores):
        preds = [c[len("I "):] for c in cores]
        if register == "formal":
            return "; ".join("I " + p for p in preds) + "."
        return "I " + _oxford(preds) + "."
    return _oxford(cores) + "."


# --- registries (surface cues only — the I/O-boundary style) -----------------

# predicates whose imperative use is a request to PRODUCE an account
_SELF_REPORT_VERBS = frozenset({
    "describe", "tell", "report", "explain", "say", "show", "state", "list",
    "account", "summarise", "summarize",
})

# predicates whose imperative use FRAMES A CONCERN — a discrimination / attention /
# self-correction STRATEGY the agent should take on AS ITS OWN (not a here-and-now
# world action). Routed to the held `induce_concern`/`ground_concern` loop: the agent
# forms the concern from the directive's OWN structure (author_signature over the held
# RelationCue lexicon) and grounds it, teacher-free. Surface cues only — the same
# registry style as _SELF_REPORT_VERBS / world_adapter._IMPERATIVE_LEADS. Overlap with
# _SELF_REPORT_VERBS is harmless: the self-report branch is checked first and returns.
_CONCERN_FRAMING_VERBS = frozenset({
    "hold", "compare", "contrast", "distinguish", "differentiate", "discriminate",
    "separate", "notice", "attend", "weigh", "judge", "decide", "learn", "focus",
})

# a self-referential topic keyword -> the held reflective faculty that answers it.
# every value is a key in reflective_faculty._DISPATCH (a real, read-only graph query).
_SELF_TARGET_KW = (
    ("organis", "self_organisation"), ("organiz", "self_organisation"),
    ("shape", "self_shape"),
    ("yourself", "self_identity"), ("identity", "self_identity"),
    ("who you are", "self_identity"), ("about you", "self_identity"),
    ("limit", "frontier"), ("frontier", "frontier"),
    ("modif", "self_modification"),
)

_SELF_WORDS = frozenset({"yourself", "you", "your", "me", "myself", "self"})

# a perception complement -> this is a describe-the-SCENE instruction, not a
# self-report, even though the embedded 'you' ('describe what YOU see') is a
# generic self-reference.
_PERCEPTION_CUES = frozenset({"see", "seeing", "look", "looking", "around",
                              "there", "scene", "perceive", "observe", "view",
                              "front", "watch"})


def _self_target_strong(text: str) -> Optional[str]:
    """A SPECIFIC self-topic keyword (organisation / shape / yourself / …) -> its
    held reflective faculty. Keyword table only; no generic-pronoun fallback."""
    low = (text or "").lower()
    for kw, tgt in _SELF_TARGET_KW:
        if kw in low:
            return tgt
    return None


def _words(text: str) -> list[str]:
    return [w.strip(",.;:?!\"'()") for w in (text or "").lower().split()]


def _has_generic_self_ref(text: str) -> bool:
    return any(w in _SELF_WORDS for w in _words(text))


def _has_perception_cue(text: str) -> bool:
    return any(w in _PERCEPTION_CUES for w in _words(text))


# --- Goal minting (mechanical graph ingest — the "action happened" record) ----

def _bind_goal_to_inbound(agent, goal, inbound=None) -> Any:
    """Mechanically bind a conversation goal to its source Message.

    The edge and origin field are provenance only; this helper does not select
    an outcome.  The edge check keeps repeated wiring idempotent, while
    ``inbound=None`` preserves callers that mint goals outside a live message.
    """
    if inbound is None or goal is None:
        return goal
    try:
        if not agent.s.has_node(goal) or not agent.s.has_node(inbound):
            return goal
        if not agent.inner.has_edge(goal, "comprehends", inbound):
            agent.inner.add_edge_unchecked(goal, "comprehends", inbound)
        if agent.s.node(goal)["attrs"].get("origin_turn_id") is None:
            agent.inner.set_attr(goal, "origin_turn_id", int(inbound.value))
    except Exception:
        # Provenance must not change the existing action bridge's compatibility
        # behavior when a host supplies an object outside the graph.
        pass
    return goal


def _mint_goal(agent, kind: str, predicate, obj, inbound=None, **extra) -> Any:
    """Mint a Goal node from the comprehended instruction and hub it to the agent
    (`has_goal`), exactly as the question driver / world_receive ingest goals.
    Mechanical translation of comprehend_text's intent into a graph node — no
    decision. Returns the Goal id.  If ``inbound`` is supplied, the goal is
    idempotently linked to that Message and records ``origin_turn_id``."""
    attrs = {"kind": kind, "predicate": predicate or "", "object": obj or "",
             "source": "conversation"}
    attrs.update({k: v for k, v in extra.items() if v is not None})
    g = agent.s.add_node("Goal", attrs)
    try:
        agent.s.add_edge(agent.agent, "has_goal", g)
    except Exception:
        agent.inner.add_edge_unchecked(agent.agent, "has_goal", g)
    _bind_goal_to_inbound(agent, g, inbound)
    from domains import interlocutor_model as _im
    _im.wanted_by(agent, g)
    return g


def _record_live_goal_event(agent, inbound, goal, kind, *, payload=None):
    """Record a lifecycle event on the inbound Goal's discourse state.

    This is mechanical provenance around the selected self-report faculty.
    The goal ID is passed directly; it is never reconstructed from event order
    or recipient. Native rules apply the lifecycle transition.
    """
    if inbound is None or goal is None or not agent.s.has_node(inbound):
        return None
    attrs = agent.s.node(inbound)["attrs"]
    state = attrs.get("discourse_state_id")
    origin = attrs.get("discourse_event_id")
    if (state is None or origin is None or not agent.s.has_node(state)
            or not agent.s.has_node(origin) or not agent.s.has_node(goal)):
        return None
    from domains.discourse_state import record_event
    ga = agent.s.node(goal)["attrs"]
    if ga.get("lifecycle_status") is None:
        agent.inner.set_attr(goal, "lifecycle_status", "proposed")
        if ga.get("status") is None:
            agent.inner.set_attr(goal, "status", "proposed")
    if goal not in agent.inner.neighbours(state, "has_active_goal"):
        agent.inner.add_edge_unchecked(state, "has_active_goal", goal)
    if origin not in agent.inner.neighbours(goal, "originated_in"):
        agent.inner.add_edge_unchecked(goal, "originated_in", origin)
    if inbound not in agent.inner.neighbours(goal, "comprehends"):
        agent.inner.add_edge_unchecked(goal, "comprehends", inbound)
    speakers = list(agent.inner.neighbours(inbound, "sent_by"))
    event = record_event(agent, state, kind=kind, speaker=agent.agent,
        addressee=speakers[0] if speakers else None,
        interaction_mode="event", payload=payload, goal=goal)
    agent.inner.run_rules()
    return event


# --- describe-scene faculty (the agent's OWN authored rules; donkey=0) --------

def attach_scene(agent, percepts: list[dict]) -> Any:
    """WORLD ADAPTER helper: give the conversing agent a perceivable Scene (a list
    of percept attr-dicts, shaped like the live eye's Features: kind + colour …).
    Mints Scene + Percept nodes and stores the scene on the agent so a subsequent
    'describe what you see' instruction can be ACTED on. Mechanical ingest."""
    scene = agent.s.add_node("Scene", {})
    for ctx in percepts:
        agent.inner.add_edge_unchecked(scene, "has_percept", agent.s.add_node("Percept", dict(ctx)))
    agent._conv_scene = scene
    native_steps = agent.inner.run_rules()
    # The scene is materialized by the native rule engine.  Keep this receipt
    # separate from any later describe/communicate outcome: this host helper
    # only ingests percepts and reads the native materialization boundary back.
    receipt = agent.s.add_node("NativeSceneMaterializationReceipt", {
        "schema": "native_scene_materialization_receipt.v1",
        "cluster": "conversation_action.scene_materialization",
        "provenance": "native_rule_readback:scene_percept_materialization",
        "native_rule": "conversation_action_scene_percept_materialization_v1",
        "scene": scene,
        "percept_count": len(percepts),
        "native_steps": int(native_steps),
        "outcome_source": "native_rule_readback",
        "python_outcome_selection": False,
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_native_scene_materialization_receipt", receipt)
    return scene


def _ensure_describe(agent):
    """Lazily build (once, cached) the agent's SELF-BUILT describe faculty + its
    production voice, reusing the proven `scripts/arc_self_report` machinery: the
    agent AUTHORS its comprehend_describe + communicate rules from framed concerns
    (via the composer, donkey=0); the LanguageProduction is its voice. Returns the
    prod, or None if the language stack is unavailable."""
    cached = getattr(agent, "_conv_describe", None)
    if cached is not None:
        return cached or None
    try:
        import scripts.arc_self_report as _asr
        from domains.language_world import LanguageWorld, teacher_stub
        from domains.language_production import LanguageProduction
        from scripts.language_test import training_bank
        _asr.build_describe_faculty(agent)
        world = LanguageWorld(agent.inner, training_bank(), teacher_stub)
        world.run()
        world.teacher_disabled = True
        prod = LanguageProduction(world)
        agent._conv_describe = (prod, _asr)
    except Exception:
        agent._conv_describe = False
        return None
    return agent._conv_describe


# frame words that carry no percept identity — skip them when picking a per-line
# token so the token lands on the distinctive word (a colour / kind word).
_LINE_STOP = frozenset({"the", "and", "thing", "that", "this", "there", "here",
                        "its", "are", "was", "see", "observe", "with", "has"})


def _conceptualize_scene_lines(agent, lines):
    """Route the produced per-percept LINES through the conceptualizer (form INTENT -> shape by
    residual-vs-THIS-interlocutor -> monitor -> commit) so the describe reply is AUDIENCE-
    DESIGNED: a GROUNDED audience (credited with some percepts) commits a terser conveyed
    subset; an UNGROUNDED/unknown one commits the explicit full set. Builds a comprehend-safe
    single-word token per line (its first distinctive word, else a positional token), forms the
    intent over those tokens, and maps the committed CONVEYED tokens back to their lines (order
    preserved). The host makes NO shape decision — WHICH tokens are conveyed is READ OFF the
    committed utterance the jabberwock's rules produced. Returns (delivered_lines, result); on
    any failure returns (lines, None) — the honest full-prose fallback."""
    import re
    if not lines:
        return [], None
    try:
        from domains import conceptualizer as _cc
        used, tokens = set(), []
        for i, ln in enumerate(lines):
            words = [w for w in re.findall(r"[a-z]+", ln.lower()) if len(w) >= 3]
            cand = next((w for w in words if w not in used and w not in _LINE_STOP), None)
            tok = cand or f"item{i}"
            used.add(tok)
            tokens.append(tok)
        lexicon = [{"form": t, "concept": t} for t in tokens]
        interlocutor = agent._interlocutor_snapshot()
        # the accumulated audience may credit concepts beyond this reply's tokens (its common
        # ground); ensure each credited-known concept stays renderable (mechanical self-surfaces).
        lexicon = agent._lexicon_with_known(lexicon, interlocutor)
        result = _cc.conceptualize_reply(agent, "inform", tokens, interlocutor, lexicon, rounds=4)
        agent._last_reply_intent = result
        committed = result["committed"]["utterance"]
        if committed is None:
            return lines, None
        conveyed = set(str(committed).split())
        delivered = [ln for tok, ln in zip(tokens, lines) if tok in conveyed]
        return (delivered or lines), result
    except Exception:
        return lines, None


def _act_describe_scene(agent, comp, inbound) -> dict:
    """ACT on a 'describe what you see' over the ATTACHED scene: the WORLD receives
    the instruction as a Message the agent perceives; the agent's OWN authored
    rules mint the describe-Goal + a produce-utterance subgoal per percept; the
    jabberwock SELF-REPORTS via its language faculty. The host only reads the
    produced lines back. served_by = the agent's authored rules.

    PHASE 3 — the concept-level content path routes through the CONCEPTUALIZER: the
    produced lines FORM a communicative intent, are SHAPED for THIS interlocutor
    (audience-designed: a grounded audience commits a terser conveyed subset, an
    ungrounded one the explicit full set), and are MONITOR-gated before delivery.
    The committed conveyed lines are then SMOOTHED into fluent prose — fluency kept,
    delivery audience-designed."""
    built = _ensure_describe(agent)
    scene = getattr(agent, "_conv_scene", None)
    if not built or scene is None:
        return {"acted": False, "reply": None, "route": "describe_scene",
                "note": "no scene attached / language stack unavailable"}
    prod, asr = built
    before_goals = {int(g.value if hasattr(g, "value") else g)
                    for g in agent.s.nodes("Goal")}
    request_scene = asr.request_scene_view(agent, scene)
    request_message = asr.world_receive(agent, request_scene, comp.raw, message=inbound)
    agent.inner.run_rules()
    # Bind only the Goal newly minted by the authored rule for this request
    # message. A global last-Goal scan can silently reuse a prior request's
    # parent when a Scene has already been described.
    goals = [g for g in agent.s.nodes("Goal")
             if agent.inner.has_node(g)
             and int(g.value if hasattr(g, "value") else g) not in before_goals
             and agent.s.node(g)["attrs"].get("kind") == "describe_scene"
             and request_message in agent.inner.neighbours(g, "comprehends")]
    goal = goals[0] if len(goals) == 1 else None
    if goal is None:
        return {"acted": False, "reply": None, "route": "describe_scene",
                "goal": None, "goal_kind": "describe_scene",
                "note": f"authored rule produced {len(goals)} request-owned parent Goals; expected exactly one"}
    _bind_goal_to_inbound(agent, goal, inbound)
    lifecycle_payload = {"action_route": "describe_scene",
                         "request_message_id": int(request_message.value if hasattr(request_message, "value") else request_message)}
    _record_live_goal_event(agent, inbound, goal, "selection", payload=lifecycle_payload)
    _record_live_goal_event(agent, inbound, goal, "execution", payload=lifecycle_payload)
    try:
        ng, nsg, lines = asr.self_report(agent, prod, parent_goal=goal)
    except Exception:
        ng, nsg, lines = 1, 0, []
    _record_live_goal_event(agent, inbound, goal,
        "action_result" if lines else "action_failure",
        payload={**lifecycle_payload,
                 "outcome": "faculty_returned" if lines else "faculty_failed_or_empty"})
    # CONCEPTUALIZE: form + shape + monitor + commit -> the audience-designed conveyed
    # subset of lines (mechanical map-back from the committed utterance). Falls back to
    # the full line set on any failure — never silent.
    delivered_lines, intent_result = _conceptualize_scene_lines(agent, lines)
    # SMOOTH: connect the agent's own per-percept produced sentences into one fluent
    # sentence, shaped by the tracked interlocutor register (the SELECTION is the
    # agent's — read off register(); the join is mechanical).
    try:
        reg = agent.register()
    except Exception:
        reg = "neutral"
    reply = smooth_scene_prose(delivered_lines, reg) if delivered_lines else None
    return {"acted": bool(lines), "reply": reply, "route": "describe_scene",
            "conceptualized": intent_result is not None,
            "intent": (intent_result or {}).get("intent"),
            "goal": goal, "goal_kind": "describe_scene",
            "subgoals": nsg, "served_by": "agent_rule:comprehend_describe+communicate",
            "note": f"the agent authored the describe/communicate rules (donkey=0); "
                    f"minted {ng} describe-Goal + {nsg} produce-utterance subgoals; "
                    f"conceptualizer-shaped delivery={intent_result is not None}"}


# --- CONCERN AUTHORING (the NL front-door to the self-authoring loop) ---------

def _act_author_concern(agent, comp, inbound=None) -> dict:
    """A concern-framing INSTRUCTION -> the agent's OWN self-authoring loop.

    THE NATURAL-LANGUAGE FRONT DOOR. Before this wiring, a directive that framed a
    strategy ("hold both open when two come out close; decide where they differ")
    reached `act_on_instruction`'s honest goal-only dead end — the Goal was minted and
    the agent reported it had no faculty to carry it out, even though it HAS the faculty
    to form a concern from it. This routes such a directive into that faculty.

    Mechanical wiring only (CLAUDE.md): (1) ingest the directive's own text as a
    `Concept.definition` (text -> node, adapter I/O); (2) fire the HELD RelationCue
    lexicon over it via `reflective_faculty.author_signature` — keyword-presence is
    perception, the SAME text->structure translation the agent uses to read any
    concept's structure, NOT a decision; (3) hand the earned signature to the agent's
    OWN `induce_concern` (the seeded ShapeDecode dequantize/mint loop) and, when it
    MINTS a genuinely-novel CapabilityAxis, `ground_concern` (the seeded composer
    dispatch). Every DECISION — does a held shape already cover this? what does the
    residual ground to? — is the seeded Rust loop's, read back here into an honest
    reply (including an honest WALL when the residual grounds to no held relation)."""
    text = comp.raw or ""
    stem = "_".join(w for w in _words(text) if w)[:56] or "steer"
    name = "steer_" + stem
    try:
        agent.s.add_node("Concept", {"name": name, "definition": text})
        sig, _defn, _cn = _rf.author_signature(agent.s, name)
    except Exception:
        sig = None
    d = comp.dispatch or {}
    goal = _mint_goal(agent, "author_concern", d.get("predicate"),
                      d.get("object"), inbound=inbound)

    if not sig:
        return {"acted": True, "route": "concern_authored", "goal": goal,
                "goal_kind": "author_concern", "concern": None,
                "served_by": "reflective_faculty:author_signature",
                "reply": "I took that as something to attend to, but my relation lexicon "
                         "grounded none of its structure — I could form no concern from it yet.",
                "note": "author_signature fired no RelationCue over the directive — honest lexicon gap"}

    ind = _rf.induce_concern(agent, sig, name_hint=name)
    minted = bool(ind.get("minted"))
    if minted:
        key = ind.get("capability_key")
        gr = _rf.ground_concern(agent, [key])
        grounded = bool(gr.get("grounded"))
        path = gr.get("form") or gr.get("path") or gr.get("wall")
        if grounded:
            reply = (f"I formed that into a new concern I hold as {key!r}, and grounded it "
                     f"as {gr.get('form') or gr.get('path')} — I can act on it.")
        else:
            reply = (f"I formed that into a new concern I hold as {key!r}, but its residual "
                     f"grounds to no held structure I can act on yet — an honest frontier.")
    else:
        key = ind.get("covered_by")
        grounded, path = False, "covered"
        reply = (f"That already matches a shape I hold ({key!r}); it named no new concern.")

    return {"acted": True, "route": "concern_authored", "goal": goal,
            "goal_kind": "author_concern",
            "served_by": "reflective_faculty:induce_concern+ground_concern",
            "reply": reply,
            "concern": {"key": key, "signature": sig, "minted": minted,
                        "grounded": grounded, "path": path},
            "note": f"authored signature {sig!r}; minted={minted}; grounded={grounded}"}


# --- ACT ---------------------------------------------------------------------

def act_on_instruction(agent, comp, inbound=None) -> dict:
    """Turn a comprehended INSTRUCTION into an ACT. Mints a Goal and routes to a
    held faculty; returns a dict carrying the produced/honest `reply` the converse
    loop speaks. Never fakes an action the agent has no faculty/world for."""
    d = comp.dispatch or {}
    pred = d.get("predicate")
    obj = d.get("object")
    pred_l = (pred or "").lower().strip(",.;:?!")

    # The comprehension faculty has already established that this is a
    # perception request with no attached world.  Preserve that cognition
    # state before generic self-reference handling: the word ``you`` in a
    # perception complement is not evidence for a self-identity report.
    if d.get("path") == "honest_no_world":
        return honest_no_world_reply(agent, comp, inbound)

    scene_attached = getattr(agent, "_conv_scene", None) is not None

    if pred_l in _SELF_REPORT_VERBS:
        strong = _self_target_strong(comp.raw)
        # 2. DESCRIBE the perceived SCENE (perception cue, scene attached) -> the
        #    self-built describe faculty. Checked before the generic self-ref
        #    fallback so 'describe what you see' is perception, not self-report.
        if scene_attached and _has_perception_cue(comp.raw) and not strong:
            out = _act_describe_scene(agent, comp, inbound)
            if out.get("reply") is not None:
                return out
        # 1. SELF-REPORT about the self -> the held reflective faculty -> prose.
        target = strong or ("self_identity" if _has_generic_self_ref(comp.raw) else None)
        if target and target in _rf._DISPATCH:
            # The held reflexive self-report rule already commits a
            # Goal{report_self} to this Message. Adopt that exact graph
            # commitment so the live faculty can attach its event-owned
            # lifecycle instead of minting a parallel Goal. Only reuse a
            # unique event-bound report_self Goal; ambiguous or unrelated
            # state keeps the ordinary mint path.
            graph_goals = ([goal for goal in agent.inner.neighbours(
                agent.agent, "has_goal")
                if agent.s.has_node(goal)
                and agent.s.node(goal)["attrs"].get("kind") == "report_self"
                and inbound is not None
                and inbound in agent.inner.neighbours(goal, "comprehends")]
                if inbound is not None else [])
            if len(graph_goals) == 1:
                goal = graph_goals[0]
                for key, value in (("predicate", pred or ""),
                                   ("object", obj or ""),
                                   ("self_target", target),
                                   ("source", "conversation")):
                    agent.inner.set_attr(goal, key, value)
                _bind_goal_to_inbound(agent, goal, inbound)
                from domains import interlocutor_model as _im
                _im.wanted_by(agent, goal)
            else:
                goal = _mint_goal(agent, "report_self", pred, obj,
                                  inbound=inbound, self_target=target)
            lifecycle_payload = {"action_route": "self_report",
                                 "faculty_target": target,
                                 "predicate": pred or ""}
            _record_live_goal_event(agent, inbound, goal, "selection",
                                    payload=lifecycle_payload)
            _record_live_goal_event(agent, inbound, goal, "execution",
                                    payload=lifecycle_payload)
            try:
                state = _rf.reflect(target, None, agent.s)
                reply = agent._surface_self_state(state)
            except Exception:
                reply = None
            _record_live_goal_event(agent, inbound, goal,
                "action_result" if reply else "action_failure",
                payload={**lifecycle_payload,
                         "outcome": "faculty_returned" if reply else "faculty_failed_or_empty"})
            return {"acted": reply is not None, "reply": reply, "route": "self_report",
                    "goal": goal, "goal_kind": "report_self",
                    "served_by": f"self_model:{target}",
                    "note": "minted a report_self Goal; content is my real self-state, "
                            "rendered through my production faculty (donkey=0)"}

        # a describe/report with no self-topic but a scene attached -> describe it.
        if scene_attached:
            out = _act_describe_scene(agent, comp, inbound)
            if out.get("reply") is not None:
                return out

    # 2.5 A CONCERN-FRAMING instruction (a discrimination / attention / self-correction
    #     STRATEGY to take on) -> the agent's OWN self-authoring loop (induce_concern /
    #     ground_concern). Checked before the honest goal-only give-up: a directive like
    #     "hold both candidates open when two come out close and decide where they differ"
    #     is not an action the agent has no world for — it is a concern the agent can FORM.
    if pred_l in _CONCERN_FRAMING_VERBS or any(w in _CONCERN_FRAMING_VERBS for w in _words(comp.raw)):
        out = _act_author_concern(agent, comp, inbound)
        if out.get("reply") is not None:
            return out

    action_evidence = d.get("language_evidence") or {}
    if (action_evidence.get("referent_status") == "ambiguous"
            or action_evidence.get("repair_evidence")
            == "ambiguous_action_target"):
        return ask_back(agent, comp, inbound)
    if action_evidence.get("anaphoric_reference") \
            and action_evidence.get("referent_status") == "unresolved":
        # An unresolved typed reference is a cognition/grounding repair, not
        # an action with a guessed object.  Reuse the existing clarification
        # faculty; no surface fallback or lexical target substitution occurs.
        return ask_back(agent, comp, inbound)
    resolved_command = None
    resolved_reference = (
        action_evidence.get("resolved_reference_status") == "supported"
        and action_evidence.get("resolved_reference_target")
        and action_evidence.get("action_target_pronoun"))
    if resolved_reference:
        import re
        resolved_command = re.sub(
            r"\b" + re.escape(str(action_evidence["action_target_pronoun"]))
            + r"\b",
            str(action_evidence["resolved_reference_target"]),
            str(comp.raw or ""), count=1, flags=re.IGNORECASE)
    # 3. A perception/nav/manipulation predicate with no attached world, or a
    #    general predicate: mint the Goal, report HONESTLY — no faked action.
    goal = _mint_goal(
        agent, "instruction", pred, obj, inbound=inbound,
        **({"resolved_command": resolved_command,
            "resolved_reference_target": action_evidence[
                "resolved_reference_target"],
            "resolved_reference_proposition_id": action_evidence[
                "resolved_reference_proposition_id"],
            "resolved_reference_source_message_id": action_evidence[
                "resolved_reference_source_message_id"],
            **({"resolved_reference_correction_id": action_evidence[
                    "resolved_reference_correction_id"],
                "resolved_reference_correction_source_message_id": action_evidence[
                    "resolved_reference_correction_source_message_id"]}
               if action_evidence.get("resolved_reference_correction_id")
               is not None else {})}
           if resolved_command else {}))
    deferred_condition = action_evidence.get("deferred_condition")
    if deferred_condition and goal is not None:
        # A typed condition changes lifecycle state; it does not authorize an
        # immediate world action. Preserve the evidence on the graph-resident
        # Goal so later cognition can resume it when the condition is observed.
        try:
            agent.inner.set_attr(goal, "status", "deferred")
            agent.inner.set_attr(goal, "defer_reason",
                                 str(action_evidence.get("condition_evidence")
                                     or "typed_condition"))
            agent.inner.set_attr(goal, "action_sequence",
                                 list(action_evidence.get("action_sequence") or
                                      [pred] if pred else []))
        except Exception:
            pass
    has_world = getattr(agent, "_conv_scene", None) is not None
    if resolved_command:
        note = (f'I understand the instruction as "{resolved_command}". '
                "I don't have a world or faculty here to carry it out.")
    elif deferred_condition:
        target = f" the {obj}" if obj else ""
        note = f'The request to {pred}{target} is deferred.'
        if not has_world:
            note += " I have no attached world/faculty to carry it out here."
    elif pred_l in _SELF_REPORT_VERBS and not has_world:
        note = (f'I took on the goal to {pred}'
                + (f' the {obj}' if obj else '')
                + ", but I have no scene attached to perceive right now.")
    else:
        note = (f'I took on the goal to {pred}'
                + (f' the {obj}' if obj else '')
                + ", but I have no attached world/faculty to carry it out here.")
    return {"acted": True, "reply": note, "route": "goal_only", "goal": goal,
            "goal_kind": "instruction", "served_by": "host_wiring",
            "note": "minted the Goal; honest action-space limit (no faculty/world attached)"}


# --- ASK-BACK ----------------------------------------------------------------

def _head_untyped_gap(comp) -> Optional[str]:
    """The LEADING content token the agent could not even POS-type (role 'gap',
    pos 'by-position') — the strongest 'I do not understand this' signal, and the
    honest trouble source to repair on. Returns its surface, or None."""
    frame = comp.frame or {}
    els = frame.get("elements") or []
    if els and els[0].get("role") == "gap" and els[0].get("pos") == "by-position":
        return els[0].get("surface")
    return None


def _first_untyped_surface(comp) -> Optional[str]:
    for g in comp.gaps or []:
        if g.get("pos") == "by-position" and (g.get("surface") or "").strip():
            return g["surface"]
    return None


def is_ask_back(comp) -> bool:
    """A comprehension GAP the agent should ASK about rather than acknowledge: an
    untyped by-position HEAD (it could not parse the utterance's head at all), or
    an honest `path=='frontier'` dispatch. A question that DID resolve to a
    faculty (meta/know/table) is NOT an ask-back — it answers."""
    if comp is None:
        return False
    d = comp.dispatch or {}
    evidence = d.get("language_evidence") or {}
    if comp.fastpath:
        return False
    if evidence.get("repair_evidence") in {
            "unresolved_selection", "knowledge_deficit",
            "ambiguous_action_target",
    }:
        return True
    head_untyped = _head_untyped_gap(comp) is not None
    if comp.kind == "question":
        # only ask back a question that is itself an honest frontier with an
        # untyped head; a resolvable self/world question answers as before.
        return d.get("path") == "frontier" and head_untyped
    return d.get("path") == "frontier" or head_untyped


def ask_back(agent, comp, inbound=None, *, focus_override=None,
             surface_kind_override=None) -> dict:
    """Produce a repair FIRST-PAIR-PART about the gap focus: an outbound Message
    with a `clarification` speech act (adjacency-pair vocabulary from the
    conversation seed), threaded `responds_to` the inbound, `expects_response`.
    The trouble source is the user's OWN word quoted back — other-initiated
    repair, never a fabricated answer. Returns the asked question as `reply`."""
    evidence = (comp.dispatch or {}).get("language_evidence") or {}
    inbound_attrs = (agent.s.node(inbound)["attrs"]
                     if inbound is not None and agent.s.has_node(inbound) else {})
    unresolved_question_reference = (
        comp.kind == "question" and inbound_attrs.get("comp_anaphor"))
    # Action-object pronouns are carried by the selected comprehension even
    # when the inbound message projection did not set comp_anaphor (notably
    # imperative "Tell him ..." and "Give her ...").  Keep that typed
    # reference distinct from an unknown lexical item at the repair surface.
    action_reference = str(evidence.get("action_target") or "").strip(
        " .,;:?!'‘’\"").casefold()
    unresolved_action_reference = bool(
        evidence.get("anaphoric_reference")
        and evidence.get("referent_status") == "unresolved"
        and action_reference)
    ambiguous_action_target = bool(
        evidence.get("referent_status") == "ambiguous"
        or evidence.get("repair_evidence") == "ambiguous_action_target")
    import re
    under_specified_temporal = bool(
        comp.kind == "question"
        and re.search(r"\b(?:which|what)\b.{0,48}\b(?:event|happened|occurred)\b"
                      r".{0,40}\b(?:first|earlier|later|last)\b",
                      str(comp.raw or ""), flags=re.IGNORECASE)
        and not re.search(r"[\"'“‘][^\"'“’]+\b(?:after|before)\b"
                          r"[^\"'”’]+[\"'”’]", str(comp.raw or ""),
                          flags=re.IGNORECASE))
    focus = (focus_override or evidence.get("repair_focus") or _head_untyped_gap(comp)
             or _first_untyped_surface(comp)
             or comp.focus or (comp.dispatch or {}).get("reason") or comp.raw)
    surface_kind = surface_kind_override or "inquire_unknown"
    if (surface_kind_override is None
            and evidence.get("repair_evidence") == "nonunderstanding_report"):
        focus = focus_override or evidence.get("repair_focus") or "understanding"
        surface_kind = "inquire_clarification"
    if unresolved_question_reference and surface_kind_override is None:
        # A typed topic with an unresolved discourse referent is not an
        # unknown word. Ask which entity the interlocutor means, using the
        # adapter's selected topic label rather than the wh-relation focus.
        focus = ((comp.dispatch or {}).get("concept")
                 or evidence.get("referent_target") or focus)
        surface_kind = "inquire_reference"
    if unresolved_action_reference and surface_kind_override is None:
        focus = action_reference
        surface_kind = "inquire_reference"
    if ambiguous_action_target and surface_kind_override is None:
        alternatives = evidence.get("action_target_alternatives") or []
        if alternatives:
            focus = " or ".join(str(item) for item in alternatives)
        surface_kind = "inquire_reference"
    if under_specified_temporal and surface_kind_override is None:
        # The missing evidence is the event pair, not the meaning of the word
        # "event". Ask for the information needed to answer the user's actual
        # temporal question.
        focus = "the two events to compare"
        surface_kind = "inquire_context"
    focus = str(focus).strip(",.;:?!") or comp.raw
    # Render the repair in the interlocutor's REGISTER (the agent's voice): the
    # held `inquire_unknown` surface quotes the real trouble source and matches
    # the register (casual "what's 'X'?" / formal "might I ask what it means?").
    # Fall back to the plain honest template if the register lexicon is absent.
    surface = None
    if ambiguous_action_target and surface_kind_override is None:
        surface = f"Which target do you mean: {focus}?"
    elif unresolved_action_reference and surface_kind_override is None:
        if action_reference in {"he", "him", "she", "her", "they", "them"}:
            surface = f"Who do you mean by '{focus}'?"
        else:
            surface = f"What do you mean by '{focus}'?"
    elif under_specified_temporal and surface_kind_override is None:
        surface = ("Which two events should I compare? Please provide the sentence "
                   "or describe both events.")
    else:
        try:
            surface = agent.surface_for(surface_kind, word=focus)
        except Exception:
            surface = None
    interpretation_attrs = {}
    if inbound is not None and agent.s.has_node(inbound):
        interpretation_id = agent.s.node(inbound)["attrs"].get(
            "communication_interpretation_id")
        if interpretation_id is not None and agent.s.has_node(interpretation_id):
            interpretation_attrs = agent.s.node(interpretation_id)["attrs"]
    embedded_content = str((comp.dispatch or {}).get(
        "embedded_question_content") or "").strip().rstrip("? .!;:")
    if (surface_kind_override == "inquire_context"
            and interpretation_attrs.get("cognitive_disposition") == "repair"
            and interpretation_attrs.get("arbitration_basis")
            == "unresolved_turn_compatible_information_request"
            and embedded_content):
        # The graph selected repair because the requested proposition has no
        # grounded answer. Name that proposition and invite an evidence source;
        # do not turn the missing fact into an assertion.
        focus = embedded_content
        surface = (f"I don't have evidence about whether {embedded_content}. "
                   "Is there a source you'd like me to check?")
    if not surface:
        surface = f'I do not understand "{focus}" — what do you mean?'

    # graph record: a clarification (repair) first-pair-part that expects a reply.
    mid = agent.s.add_node("Message", {"from": "agent", "text": surface,
                                       "trouble_source": focus})
    try:
        sa = agent._concept_by_name("clarification")
    except Exception:
        sa = None
    if sa is None:
        sa = agent.s.add_node("Concept", {"name": "clarification"})
    agent.inner.add_edge_unchecked(mid, "has_speech_act", sa)
    agent.inner.add_edge_unchecked(agent.agent, "sent", mid)
    if inbound is not None:
        agent.inner.add_edge_unchecked(mid, "responds_to", inbound)
    try:
        agent.inner.set_attr(mid, "expects_response", True)
    except Exception:
        pass

    return {"asked": True, "reply": surface, "route": "ask_back", "focus": focus,
            "message": mid, "served_by": "host_wiring",
            "note": "a repair first-pair-part (clarification speech act) quoting the "
                    "real trouble source; no content synthesized for the by-position gap"}


# --- WORDPLAY / SATISFIABLE / HONEST-NO-WORLD delivery ------------------------
#
# Mechanical delivery of comprehend_text's new robust-routing dispatches. The
# CONTENT is the faculty's own computation (the morphology-inferred gloss, the
# real held rule, the honest world-limit); this module only reads it back and
# records the graph event. No decision over graph state.

def wordplay_reply(agent, comp, inbound=None) -> dict:
    """Deliver the WORDPLAY reply for a comprehended coinage: the wordplay
    faculty infers a playful reading FROM SHAPE (flagged as inference) and
    composes the reply, register-shaped. Mints a Coinage node (the "engaged it"
    record). The reading is the faculty's; this only reads it back."""
    from domains import wordplay as _wp
    d = comp.dispatch or {}
    analysis = d.get("analysis")
    if not analysis:
        return {"acted": False, "reply": None, "route": "wordplay"}
    try:
        reg = agent.register()
    except Exception:
        reg = "neutral"
    try:
        reply = _wp.compose_reply(agent, analysis, reg)
        gloss = _wp.infer_gloss(analysis)
    except Exception:
        return {"acted": False, "reply": None, "route": "wordplay"}
    node = None
    try:
        node = agent.s.add_node("Coinage", {
            "word": analysis.get("word", ""), "kind": analysis.get("kind", ""),
            "inferred_gloss": gloss, "source": "wordplay"})
        agent.inner.add_edge_unchecked(agent.agent, "engaged", node)
    except Exception:
        node = None
    return {"acted": reply is not None, "reply": reply, "route": "wordplay",
            "coinage": analysis.get("word"), "analysis_kind": analysis.get("kind"),
            "inferred_gloss": gloss, "node": node,
            "served_by": "wordplay_faculty",
            "note": "a shape-inferred playful reading (morphology/sound), flagged as "
                    "inference — not a fabricated dictionary definition"}


def _single_failed_subtask_dimension(agent, evaluation_groups):
    """Use panel case links to refine a whole-turn failure with one cause.

    When a failed whole turn has exactly one failed, independently scored
    subtask on the same prompt, selecting that subtask gives Jabberwock a
    concrete learning target. If any current whole-turn case has multiple
    failed components, keep curriculum scope at the whole-turn level: another
    easier single-subtask miss in the same batch must not mask evidence of a
    cross-family composition failure.
    """
    batches = {int(node.value): node for node in agent.s.nodes(
        "ConversationEvaluationBatch") if agent.inner.has_node(node)}
    # A repeatedly failing task is not necessarily the most useful next lesson.
    # In particular, the same code example can recur in every panel while
    # broader dialogue families remain untouched. Keep the whole-turn evidence
    # useful, but choose among its single failed components by Jabberwock's
    # own prior curriculum coverage before using recurrence as a tie-break.
    prior_dimension_selections = {}
    for selection in agent.s.nodes("SelfCurriculumSelection"):
        if not agent.inner.has_node(selection):
            continue
        dimension = str(agent.s.node(selection)["attrs"].get(
            "selected_evaluation_dimension") or "").strip()
        if dimension:
            prior_dimension_selections[dimension] = (
                prior_dimension_selections.get(dimension, 0) + 1)
    candidates = []
    for dimension, rows in evaluation_groups.items():
        if not dimension.casefold().startswith("whole-turn "):
            continue
        for _priority, _promoted, concern_id, concern, attrs in rows:
            batch_id = int(attrs.get("latest_evaluation_batch_id") or 0)
            batch = batches.get(batch_id)
            if batch is None:
                continue
            linked_cases = [case for case in agent.inner.neighbours(
                batch, "contains_case") if agent.inner.has_node(case)]
            whole_cases = [agent.s.node(case)["attrs"] for case in linked_cases
                           if agent.s.node(case)["attrs"].get("dimension") == dimension
                           and not agent.s.node(case)["attrs"].get("passed")]
            for whole_case in whole_cases:
                prompt = str(whole_case.get("prompt") or "")
                if not prompt:
                    continue
                failed_components = {
                    str(case_attrs.get("dimension") or "")
                    for case_attrs in (agent.s.node(case)["attrs"]
                                       for case in linked_cases)
                    if str(case_attrs.get("prompt") or "") == prompt
                    and not case_attrs.get("passed")
                    and str(case_attrs.get("dimension") or "").casefold().startswith(
                        ("multi-ask ", "multi-turn "))
                    and str(case_attrs.get("dimension") or "") in evaluation_groups
                }
                if len(failed_components) > 1:
                    # Composition failures take precedence over narrowing a
                    # separate one-component turn from this same evaluation.
                    return None
                if len(failed_components) == 1:
                    component = next(iter(failed_components))
                    candidates.append((
                        prior_dimension_selections.get(component, 0),
                        int(attrs.get("evaluation_recurrence_count") or 1),
                        concern_id, component))
    if not candidates:
        return None
    candidates.sort(key=lambda row: (row[0], -row[1], -row[2], row[3]))
    # Refinement is only useful when this component is as under-practiced as
    # the least-covered open dialogue family overall. Otherwise return control
    # to the portfolio selector so recurring bulk/code misses cannot starve
    # ordinary conversation abilities such as summarizing, rewriting, or
    # clarification.
    least_covered = min(
        (prior_dimension_selections.get(dimension, 0)
         for dimension in evaluation_groups), default=0)
    if candidates[0][0] > least_covered:
        return None
    return candidates[0][3]


_CURRICULUM_FRAME_STOPWORDS = frozenset({
    "about", "after", "also", "and", "are", "based", "choose", "could",
    "decide", "from", "help", "improve", "improving", "into", "learn",
    "learning", "next", "one", "own", "pick", "practice", "recent",
    "select", "should", "skill", "something", "that", "the", "their",
    "these", "this", "those", "through", "to", "useful", "using", "what",
    "when", "where", "which", "with", "work", "would", "your",
})


def _curriculum_relevance_score(attrs, framing: str | None) -> float:
    """Return normalized lexical relevance for a user's explicit framing."""
    if not framing:
        return 0.0
    query = {word for word in re.findall(r"[a-z]+", framing.casefold())
             if len(word) > 2 and word not in _CURRICULUM_FRAME_STOPWORDS}
    if not query:
        return 0.0
    content = str(attrs.get("content") or "")
    terms = set(re.findall(r"[a-z]+", content.casefold()))
    return round(len(query & terms) / len(query), 4)


_CURRICULUM_TRACE_KEYS = (
    "comp_kind", "comp_content", "comp_dispatch_path", "comp_intent",
    "comp_predicate", "sak_kind", "sak_first_pos", "sak_first_role",
    "sak_ends_q", "sak_pending", "turn_interpretation_kind",
    "turn_interpretation_conflict", "self_improvement_route",
    "reply_quality_reason", "reply_quality_reply_class",
    "reply_quality_score", "communication_route", "turn_outcome",
    "turn_reply_source", "reply_from",
)


def _curriculum_trace_from_message(attrs: dict) -> dict:
    """Copy only the graph-recorded parse/dispatch fields, verbatim."""
    return {key: attrs[key] for key in _CURRICULUM_TRACE_KEYS
            if key in attrs and attrs.get(key) is not None}


_CURRICULUM_INTERPRETATION_FIELDS = (
    "dispatch_path", "native_kind", "kind_conflict", "intent",
    "arbitration_basis", "kind", "communicative_force", "cognitive_goal",
    "schema", "status",
)


def _curriculum_communication_interpretation(agent, source_node,
                                             attrs: dict | None = None):
    """Read the linked graph CommunicationInterpretation verbatim.

    The failed turn's parse/dispatch trace alone omitted the upstream
    interpretation boundary.  This helper follows the exact graph link
    (`communication_interpretation_id` or `has_interpretation`/`interprets`)
    and copies only the recorded fields; nothing is synthesized.
    """
    if attrs is None:
        attrs = agent.s.node(source_node)["attrs"]
    candidate_ids = []
    ref = attrs.get("communication_interpretation_id")
    if isinstance(ref, dict):
        ref = ref.get("__nid__", ref.get("id"))
    if ref is not None:
        try:
            candidate_ids.append(int(ref))
        except (TypeError, ValueError):
            pass
    for node in agent.inner.neighbours(source_node, "has_interpretation"):
        if agent.inner.has_node(node) and agent.s.node(node)["type"] == (
                "CommunicationInterpretation"):
            candidate_ids.append(int(node.value))
    for node in agent.inner.in_neighbours(source_node, "interprets"):
        if agent.inner.has_node(node) and agent.s.node(node)["type"] == (
                "CommunicationInterpretation"):
            candidate_ids.append(int(node.value))
    seen = set()
    for cid in candidate_ids:
        if cid in seen:
            continue
        seen.add(cid)
        node = srs.NodeID(cid)
        if not agent.inner.has_node(node) or agent.s.node(node)["type"] != (
                "CommunicationInterpretation"):
            continue
        ca = agent.s.node(node)["attrs"]
        row = {"node_id": cid, "type": "CommunicationInterpretation"}
        for key in _CURRICULUM_INTERPRETATION_FIELDS:
            if key in ca and ca.get(key) is not None:
                row[key] = ca[key]
        return row, {
            "node_id": cid,
            "type": "CommunicationInterpretation",
            "fields": sorted(key for key in _CURRICULUM_INTERPRETATION_FIELDS
                             if key in ca and ca.get(key) is not None),
        }
    return None, None


def _curriculum_evaluation_case(agent, attrs: dict) -> dict | None:
    case_key = str(attrs.get("evaluation_case_key") or "").strip()
    if not case_key:
        return None
    matches = []
    for node in agent.s.nodes("ConversationEvaluationCase"):
        if not agent.s.has_node(node):
            continue
        ca = agent.s.node(node)["attrs"]
        if str(ca.get("case_key") or "").strip() != case_key:
            continue
        matches.append((int(node.value), node, ca))
    if not matches:
        return None
    matches.sort(key=lambda row: row[0])
    _cid, node, ca = matches[-1]
    prompt = str(ca.get("prompt") or "").strip()
    trace = ca.get("dispatch_trace") or attrs.get("evaluation_dispatch_trace") or {}
    if not prompt or not isinstance(trace, dict) or not trace:
        return None
    communication_interpretation, communication_interpretation_source = (
        _curriculum_communication_interpretation(agent, node, ca))
    if communication_interpretation is None:
        return None
    return {
        "utterance": prompt,
        "utterance_source": {
            "node_id": int(node.value), "type": "ConversationEvaluationCase",
            "field": "prompt", "case_key": case_key,
        },
        "trace": dict(trace),
        "trace_source": {
            "node_id": int(node.value), "type": "ConversationEvaluationCase",
            "field": "dispatch_trace",
        },
        "evaluation": {
            "kind": "independent_evaluation_case",
            "case_id": int(node.value),
            "case_key": case_key,
            "dimension": ca.get("dimension"),
            "scenario": ca.get("scenario"),
            "failure": ca.get("failure"),
            "passed": bool(ca.get("passed")),
            "reply": str(ca.get("reply") or "")[:1200],
            "prior_turn": str(ca.get("prior_turn") or ""),
            "prior_turns": list(ca.get("prior_turns") or []),
            "observed_dialogue": list(ca.get("observed_dialogue") or []),
        },
        "evaluation_source": {
            "node_id": int(node.value), "type": "ConversationEvaluationCase",
            "case_key": case_key,
        },
        "communication_interpretation": communication_interpretation,
        "communication_interpretation_source": (
            communication_interpretation_source),
        "complete": True,
    }


def _curriculum_linked_replay_evidence(agent, concern_node) -> dict | None:
    """Read existing graph-recorded independent replay evidence for a concern."""
    lessons = []
    for node in agent.inner.in_neighbours(concern_node, "reviewed_by"):
        if not agent.inner.has_node(node):
            continue
        if agent.s.node(node)["type"] != "LessonCandidate":
            continue
        attrs = agent.s.node(node)["attrs"]
        lessons.append((1 if attrs.get("status") in {"adopted", "retained"} else 0,
                        int(node.value), node, attrs))
    if not lessons:
        return None
    lessons.sort(key=lambda row: (row[0], row[1]), reverse=True)
    _rank, lesson_id, lesson_node, la = lessons[0]
    replays = []
    for node in agent.inner.neighbours(lesson_node, "validated_by"):
        if not agent.inner.has_node(node):
            continue
        if agent.s.node(node)["type"] != "LessonReplay":
            continue
        ra = agent.s.node(node)["attrs"]
        replays.append({
            "node_id": int(node.value), "evaluator_id": ra.get("evaluator_id"),
            "outcome": ra.get("outcome"),
            "passed_cases": ra.get("passed_cases"),
            "total_cases": ra.get("total_cases"),
            "validation_kind": ra.get("validation_kind"),
        })
    witnesses = []
    passed_cases_included = False
    witness_nodes = []
    for node in agent.inner.neighbours(lesson_node, "has_construction_witness"):
        if not agent.inner.has_node(node):
            continue
        if agent.s.node(node)["type"] != "IndependentConstructionReplayWitness":
            continue
        wa = agent.s.node(node)["attrs"]
        witness_nodes.append((int(node.value), node, wa))
    for wid, node, wa in sorted(witness_nodes, key=lambda row: row[0], reverse=True):
        row = {
            "node_id": wid, "evaluator_id": wa.get("evaluator_id"),
            "outcome": wa.get("outcome"), "passed_cases": wa.get("passed_cases"),
            "total_cases": wa.get("total_cases"),
            "candidate_name": wa.get("candidate_name"),
        }
        if wa.get("outcome") == "passed" and not passed_cases_included:
            row["cases"] = list(wa.get("cases") or [])
            passed_cases_included = True
        witnesses.append(row)
    if not replays and not witnesses:
        return None
    return {
        "kind": "independent_replay_evidence",
        "lesson_id": lesson_id,
        "lesson_status": la.get("status"),
        "lesson_verdict": la.get("verdict"),
        "selected_evaluation_dimension": la.get("selected_evaluation_dimension"),
        "replays": replays,
        "witnesses": witnesses,
        "source": {
            "lesson_id": lesson_id, "lesson_type": "LessonCandidate",
            "replay_ids": [row["node_id"] for row in replays],
            "witness_ids": [row["node_id"] for row in witnesses],
        },
    }


def concern_replayable_evidence(agent, concern, attrs: dict | None = None) -> dict | None:
    """Return exact graph-recorded failed-turn evidence for a curriculum concern.

    Nothing is synthesized: the utterance, parse/dispatch trace and independent
    evaluation evidence are copied verbatim from linked graph nodes.  If any of
    the three is absent the concern has no replayable evidence and is skipped.
    """
    if attrs is None:
        attrs = agent.s.node(concern)["attrs"]
    queue = [(int(concern.value), concern, attrs, 0)]
    visited = set()
    utterance = None
    trace = None
    utterance_source = None
    trace_source = None
    evaluation = None
    evaluation_source = None
    communication_interpretation = None
    communication_interpretation_source = None
    while queue:
        cid, node, ca, depth = queue.pop(0)
        if cid in visited or depth > 3:
            continue
        visited.add(cid)
        direct = _curriculum_evaluation_case(agent, ca)
        if direct is not None:
            return direct
        # Observed episode fallback (independent panel / multi-turn episode).
        observed = ca.get("observed_dialogue")
        if observed and utterance is None:
            turns = observed if isinstance(observed, (list, tuple)) else []
            for message in reversed(turns):
                if (isinstance(message, dict) and str(message.get("role") or "")
                        == "user" and str(message.get("text") or "").strip()):
                    utterance = str(message.get("text")).strip()
                    utterance_source = {
                        "node_id": cid, "type": "SelfConcern",
                        "field": "observed_dialogue",
                    }
                    break
            obs_trace = ca.get("evaluation_dispatch_trace")
            if isinstance(obs_trace, dict) and obs_trace and trace is None:
                trace = dict(obs_trace)
                trace_source = {"node_id": cid, "type": "SelfConcern",
                                "field": "evaluation_dispatch_trace"}
            if utterance is not None and trace is not None and evaluation is None:
                evaluation = {
                    "kind": "observed_dialogue",
                    "dimension": ca.get("evaluation_dimension"),
                    "failure": ca.get("evaluation_failure"),
                    "evaluation_case_key": ca.get("evaluation_case_key"),
                    "observed_dialogue": list(turns),
                }
                evaluation_source = {"node_id": cid, "type": "SelfConcern",
                                     "field": "observed_dialogue"}
                communication_interpretation, communication_interpretation_source = (
                    _curriculum_communication_interpretation(agent, node, ca))
        # Original recorded turn via about_message.
        for message in agent.inner.neighbours(node, "about_message"):
            if not agent.inner.has_node(message):
                continue
            if agent.s.node(message)["type"] != "Message":
                continue
            ma = agent.s.node(message)["attrs"]
            msg_text = str(ma.get("text") or ma.get("comp_content") or "").strip()
            msg_trace = _curriculum_trace_from_message(ma)
            if msg_text and msg_trace and utterance is None:
                utterance = msg_text
                utterance_source = {
                    "node_id": int(message.value), "type": "Message",
                    "field": "text", "text_sha256": __import__("hashlib").sha256(
                        msg_text.encode("utf-8")).hexdigest(),
                }
                trace = msg_trace
                trace_source = {
                    "node_id": int(message.value), "type": "Message",
                    "fields": sorted(msg_trace),
                }
                communication_interpretation, communication_interpretation_source = (
                    _curriculum_communication_interpretation(agent, message, ma))
        if evaluation is None:
            linked = _curriculum_linked_replay_evidence(agent, node)
            if linked is not None:
                evaluation = linked
                evaluation_source = linked.get("source")
        # Follow explicitly named source concerns in the recorded content.
        for source_id in re.findall(r"concern #(\d+)", str(ca.get("content") or "")):
            source_node = srs.NodeID(int(source_id))
            if (int(source_id) not in visited and agent.inner.has_node(source_node)
                    and agent.s.node(source_node)["type"] == "SelfConcern"):
                queue.append((int(source_id), source_node,
                              agent.s.node(source_node)["attrs"], depth + 1))
    if (not utterance or not isinstance(trace, dict) or not trace
            or not evaluation or not communication_interpretation):
        return None
    return {
        "utterance": utterance,
        "utterance_source": utterance_source,
        "trace": trace,
        "trace_source": trace_source,
        "evaluation": evaluation,
        "evaluation_source": evaluation_source,
        "communication_interpretation": communication_interpretation,
        "communication_interpretation_source": communication_interpretation_source,
        "complete": True,
    }


def select_curriculum_concerns(agent, *, limit: int = 8,
                               framing: str | None = None,
                               require_replayable_evidence: bool = True):
    """Select diverse open concerns, ranking within the user's framing."""
    eligible = []
    seen = set()
    previously_selected = set()
    for selection in agent.s.nodes("SelfCurriculumSelection"):
        if not agent.inner.has_node(selection):
            continue
        selection_attrs = agent.s.node(selection)["attrs"]
        if selection_attrs.get("status") not in {
                "selected", "submitted", "staged", "adopted"}:
            continue
        for concern in agent.inner.neighbours(selection, "selected_concern"):
            if not agent.inner.has_node(concern):
                continue
            concern_attrs = agent.s.node(concern)["attrs"]
            if concern_attrs.get("source") == "independent_evaluation":
                # A newly ingested independent batch is fresh evidence even
                # when it replayed the same checkpoint with more task families.
                # Bind each selection to the batch so one narrow selection
                # cannot starve new breadth evidence on a stable learner.
                selected_batch = selection_attrs.get(
                    "selected_evaluation_batch_id")
                if selected_batch is not None:
                    if int(selected_batch) == int(
                            concern_attrs.get("latest_evaluation_batch_id") or 0):
                        previously_selected.add(int(concern.value))
                    continue
                # Legacy selections have only a checkpoint binding. Preserve
                # their duplicate protection for the exact evidence they saw.
                selected_hash = selection_attrs.get(
                    "selected_evaluation_checkpoint_sha256")
                if (selected_hash and selected_hash == concern_attrs.get(
                        "evaluation_checkpoint_sha256")):
                    previously_selected.add(int(concern.value))
            else:
                previously_selected.add(int(concern.value))
    for concern in agent.s.nodes("SelfConcern"):
        if not agent.inner.has_node(concern):
            continue
        attrs = agent.s.node(concern)["attrs"]
        if (attrs.get("status") not in {"noted", "promoted"}
                or attrs.get("source") not in {
                    "human_feedback", "conversation", "implicit",
                    "independent_evaluation", "teacher_learning",
                    "self_curriculum"}
                or attrs.get("kind") not in {
                    "reply_fix", "unanswered", "code_write", "reply_quality",
                    "self_improvement", "lesson_adoption"}
                or int(concern.value) in previously_selected
                or not str(attrs.get("content") or "").strip()):
            continue
        if attrs.get("source") == "self_curriculum":
            # A selection opens a wrapper concern containing the concern(s) it
            # selected.  A multi-concern wrapper (or one explicitly marked as
            # a wrapper) must never be re-selected as a fresh gap: that would
            # re-bundle concerns and turn one failed cycle into a recursive
            # target.  The original concern(s) stay eligible.
            if (int(attrs.get("selected_count") or 0) > 1
                    or attrs.get("curriculum_wrapper") is True):
                continue
        if attrs.get("source") in {"teacher_learning", "self_curriculum"}:
            # These learning-pipeline concerns are eligible only while the
            # graph's own promotion bridge still records them as unhandled
            # (comprehend_first), not after an experiment pipeline processed
            # them. This keeps finished experiment concerns from starving
            # genuine remaining gaps.
            standing = [node for node in agent.inner.neighbours(
                concern, "promoted_to") if agent.inner.has_node(node)]
            if standing and all(
                    str(agent.s.node(node)["attrs"].get("pipeline") or "")
                    == "experiment" for node in standing):
                continue
        content_key = " ".join(str(attrs.get("content") or "").split()).casefold()
        if content_key in seen:
            continue
        if require_replayable_evidence and concern_replayable_evidence(
                agent, concern, attrs) is None:
            # A concern without a graph-recorded utterance, trace and
            # independent evaluation cannot ground a teacher request.  Skip
            # it rather than fabricating evidence or sending an empty prompt.
            continue
        seen.add(content_key)
        eligible.append((
            int(attrs.get("priority") or 0),
            1 if attrs.get("status") == "promoted" else 0,
            int(concern.value), concern, attrs))
    eligible.sort(key=lambda row: row[:3], reverse=True)
    # Independent dialogue evaluations are a capability portfolio. Teach one
    # coherent dimension at a time so a teacher request does not conflate
    # ambiguity, grounding, context retention, task execution, and composition
    # into a fictitious universal operation. Balance attention across all
    # observed families by selecting the dimension Jabberwock has studied least
    # often; repeated failure and concern priority break ties. Only a majority
    # of terminal no-response errors temporarily elevates shared availability.
    evaluation_groups = {}
    for row in eligible:
        attrs = row[4]
        if attrs.get("source") == "independent_evaluation":
            dimension = str(attrs.get("evaluation_dimension") or "").strip()
            if dimension:
                evaluation_groups.setdefault(dimension, []).append(row)
    if evaluation_groups:
        availability_rows = evaluation_groups.get(
            "response generation availability", [])
        availability_ratio = max((
            (float(item[4].get("evaluation_no_response_count") or 0)
             / max(1.0, float(item[4].get("evaluation_total_cases") or 1)))
            for item in availability_rows), default=0.0)
        # Avoid hard-wiring whole-turn failures above everyday task families.
        # Coverage is the count of Jabberwock's own prior selections per
        # dimension, not the number of authored examples in the evaluator.
        prior_dimension_selections = {}
        prior_dimension_tokens = []
        structural_tokens = {
            "multi", "ask", "asks", "whole", "turn", "same", "family",
            "completeness", "subtask", "subtasks", "request", "requests",
        }
        for selection in agent.s.nodes("SelfCurriculumSelection"):
            if not agent.inner.has_node(selection):
                continue
            dimension = str(agent.s.node(selection)["attrs"].get(
                "selected_evaluation_dimension") or "").strip()
            if dimension:
                prior_dimension_selections[dimension] = (
                    prior_dimension_selections.get(dimension, 0) + 1)
                tokens = set(re.findall(r"[a-z]+", dimension.casefold()))
                prior_dimension_tokens.append(tokens - structural_tokens)
        def prior_content_overlap(dimension):
            tokens = (set(re.findall(r"[a-z]+", dimension.casefold()))
                      - structural_tokens)
            return max((len(tokens & prior) / max(1, len(tokens | prior))
                        for prior in prior_dimension_tokens), default=0.0)
        focus_dimension = _single_failed_subtask_dimension(
            agent, evaluation_groups)
        if focus_dimension is None:
            focus_dimension = min(
                evaluation_groups,
                key=lambda dimension: (
                    0 if (dimension == "response generation availability"
                          and availability_ratio >= 0.5) else 1,
                    prior_dimension_selections.get(dimension, 0),
                    # At equal practice, prefer an open complete-trajectory
                    # concern so dialogue integration gets real curriculum
                    # time instead of losing every tie to a one-turn label.
                    0 if dimension.casefold().startswith((
                        "whole-turn ", "multi-turn ")) else 1,
                    prior_content_overlap(dimension),
                    -max(item[0] for item in evaluation_groups[dimension]),
                    -max(int(item[4].get("evaluation_recurrence_count") or 1)
                         for item in evaluation_groups[dimension]),
                    dimension.casefold()))
        eligible = evaluation_groups[focus_dimension]
    # Round-robin across concern kinds before filling remaining slots so one
    # repeatedly observed failure class cannot stand in for bulk coverage.
    queues = {}
    for row in eligible:
        queues.setdefault(row[4].get("kind"), []).append((row[3], row[4]))
    kind_order = ["reply_fix", "self_improvement", "unanswered",
                  "code_write", "reply_quality"]
    kind_order.extend(sorted(set(queues) - set(kind_order), key=str))
    selected = []
    while len(selected) < limit and any(queues.values()):
        # Include every kind admitted by the filter above. Omitting a new kind
        # leaves a non-empty queue that can never be popped, pinning AGENT_LOCK
        # forever when that kind is the only open concern (as with independent
        # conversation-panel failures).
        available_kinds = [kind for kind in kind_order if queues.get(kind)]
        if framing:
            available_kinds.sort(
                key=lambda kind: _curriculum_relevance_score(
                    queues[kind][0][1], framing), reverse=True)
        for kind in available_kinds:
            if queues.get(kind) and len(selected) < limit:
                selected.append(queues[kind].pop(0))
    return selected


def source_evidence_fallback(agent, inbound=None) -> dict:
    """Ask for the missing source locator when no grounded source is held."""
    goal = _mint_goal(
        agent, "source_evidence_fallback", "locate", "Ocelot source evidence",
        inbound=inbound, status="blocked", evidence_status="missing")
    reply = ("I don't have the Ocelot source evidence for that route attached "
             "here. Please name the file or share the relevant excerpt, and "
             "I'll trace it from that evidence.")
    return {"acted": True, "goal": goal, "goal_kind": "source_evidence_fallback",
            "route": "honest_no_world", "reply": reply,
            "served_by": "source_evidence_or_clarification"}



def satisfiable_reply(agent, comp, inbound=None) -> dict:
    """Answer an instruction SATISFIABLE from held data. 'rules' -> NAME one held
    RuleSummary (real graph data, via self_model's own describer); 'organisation'
    -> the self_organisation reflective faculty -> produced prose. Never 'understood'."""
    d = comp.dispatch or {}
    target = d.get("target")
    if target == "self_curriculum":
        from domains.teacher_construction_replay import SELF_CURRICULUM_OPERATION
        retained = [n for n in agent.s.nodes("LearnedInstructionConstruction")
                    if agent.inner.has_node(n)
                    and agent.s.node(n)["attrs"].get("status") == "adopted"
                    and agent.s.node(n)["attrs"].get("operation")
                    == SELF_CURRICULUM_OPERATION]
        # Revisions of one retained operation coexist as history. Use the most
        # recently adopted version for the live consumer after replay, while
        # preserving earlier evidence and lineage in the graph.
        construction = max(retained, key=lambda n: int(n.value)) if retained else None
        # Before the first witness, this same path is the bounded bootstrap
        # mechanism that assembles the initial teacher request. It is explicitly
        # reported as provisional; later turns are backed by the retained graph
        # construction and still make no claim until replay/adoption succeeds.
        bootstrap = construction is None

        previous = None
        if inbound is not None:
            previous = next((n for n in agent.inner.neighbours(
                inbound, "has_curriculum_selection") if agent.inner.has_node(n)), None)
        if previous is not None:
            selection = previous
            selected_edges = list(agent.inner.neighbours(selection, "selected_concern"))
            selected = [n for n in selected_edges if agent.inner.has_node(n)]
            new_edges = list(agent.inner.neighbours(selection, "opened_concern"))
            opened = new_edges[0] if new_edges else None
        else:
            framing = (str(agent.s.node(inbound)["attrs"].get("text") or "")
                       if inbound is not None and agent.inner.has_node(inbound)
                       else "")
            # One TeacherRequest owns one genuine remaining concern.  Bundling
            # several concerns into one request conflated unrelated failures
            # and let a single proposal masquerade as coverage for all of them.
            # Other concerns stay eligible because only the selected concern
            # is bound into this SelfCurriculumSelection.
            selected_rows = select_curriculum_concerns(
                agent, framing=framing, limit=1)
            if not selected_rows:
                goal = _mint_goal(
                    agent, "select_curriculum", "inspect", "conversation_profile",
                    inbound=inbound, status="completed")
                return {"acted": True, "reply": (
                    "I checked my unresolved conversation concerns, but none is "
                    "eligible for a bulk curriculum request. I have not claimed "
                    "a new capability."), "route": "satisfiable",
                    "goal": goal,
                    "served_by": "self_curriculum:conversation_profile"}
            selected = [row[0] for row in selected_rows]
            selected_evidence = [concern_replayable_evidence(agent, node, attrs)
                                 for node, attrs in selected_rows]
            source_ids = [int(node.value) for node, _attrs in selected_rows]
            kinds = sorted({str(attrs.get("kind") or "")
                            for _node, attrs in selected_rows})
            relevance = [{
                "concern_id": int(node.value),
                "capability_label": (str(attrs.get("evaluation_dimension")
                                          or attrs.get("kind") or "")),
                "relevance_score": _curriculum_relevance_score(attrs, framing),
                "family": str(attrs.get("kind") or ""),
            } for node, attrs in selected_rows]
            selected_dimension = str(
                selected_rows[0][1].get("evaluation_dimension") or "")
            # Episode shape is authoritative. Several real panel dimensions
            # (e.g. "conversation preference update" and "conversation
            # revision follow-up") describe multi-turn work without a
            # "multi-turn"/"whole-turn" prefix. Inferring from the label
            # silently collapsed those four-message tasks into one prompt.
            observed_task_dialogue = selected_rows[0][1].get(
                "observed_dialogue") or []
            label_requires_task_dialogue = (
                selected_dimension.casefold().startswith("multi-turn ")
                or selected_dimension.casefold().startswith(
                    ("whole-turn mixed conversation ", "whole-turn multi-turn ")))
            requires_task_dialogue = (
                label_requires_task_dialogue
                or (isinstance(observed_task_dialogue, (list, tuple))
                    and len(observed_task_dialogue) >= 4))
            task_dialogue = []
            if requires_task_dialogue and isinstance(
                    observed_task_dialogue, (list, tuple)):
                # Preserve the complete sequence for the dispatcher's
                # fail-closed validator. Do not filter malformed messages or
                # shift later turns into the wrong role positions.
                task_dialogue = [
                    ({"role": message.get("role"),
                      "text": message.get("text")}
                     if isinstance(message, dict)
                     else {"role": None, "text": None})
                    for message in observed_task_dialogue]
            original = "\n".join(
                f"[{attrs.get('kind')} concern #{int(node.value)}] "
                # Keep the full discriminating evidence for ordinary user
                # feedback: cutting at 360 chars can remove the requested
                # behavior and caveats, making Qwen invent the missing end.
                + " ".join(str(attrs.get("content") or "").split())[:800]
                for node, attrs in selected_rows)
            selection = agent.s.add_node("SelfCurriculumSelection", {
                "status": "selected", "operation": SELF_CURRICULUM_OPERATION,
                "teacher_dispatch_contract": "jabberwock_selection_to_teacher.v1",
                "selection_policy": (
                    "least_practiced_open_evaluation_dimension"
                    if selected_rows[0][1].get("source") == "independent_evaluation"
                    else "deduplicated_diverse_open_conversation_concerns"),
                "selected_evaluation_dimension": selected_rows[0][1].get(
                    "evaluation_dimension"),
                "selected_evaluation_checkpoint_sha256": selected_rows[0][1].get(
                    "evaluation_checkpoint_sha256"),
                "selected_evaluation_batch_id": selected_rows[0][1].get(
                    "latest_evaluation_batch_id"),
                "selected_task_dialogue_required": requires_task_dialogue,
                "selected_task_dialogue_turns": len(task_dialogue) // 2,
                "selected_concern_ids": source_ids,
                "selected_kinds": kinds,
                "selected_count": len(selected_rows),
                "selection_framing": framing[:600],
                "selected_relevance": relevance,
                "selection_strategy": "graph_priority_and_family_diversity"
                                      + ("_with_framing_relevance" if framing else ""),
                "selected_evidence_complete": all(
                    bool(evidence) for evidence in selected_evidence),
            })
            # Preserve the selected concern's actual kind. A reply_quality
            # panel gap is an experiment-shaped learning target, not a fixed
            # upload/vision reply_fix tag; forcing reply_fix routed it through
            # the fixed compreh-fix correspondence table and left it stalled
            # with no axis. Unknown/empty kinds keep the legacy fallback.
            selected_kind = str(selected_rows[0][1].get("kind") or "").strip()
            opened_kind = (selected_kind if selected_kind in {
                "reply_fix", "reply_quality", "unanswered", "code_write",
                "self_improvement", "knowledge", "instruction",
            } else "reply_fix")
            opened = agent.s.add_node("SelfConcern", {
                "status": "noted", "source": "self_curriculum",
                "kind": opened_kind, "content": original,
                "promote_requested": 1.0, "selected_count": len(selected_rows),
                "curriculum_wrapper": True,
                # The selection already owns a graph-linked TeacherRequest.
                # Mark that ownership so the older StandingConcern bridge
                # does not launch a duplicate, differently labeled Qwen call.
                "curriculum_teacher_request_minted": True,
                # Keep the exact Qwen-free episode on the graph request path;
                # the compact concern text is not a substitute for its turns.
                "task_dialogue": task_dialogue,
                "task_dialogue_required": requires_task_dialogue,
                "evaluation_dimension": selected_rows[0][1].get(
                    "evaluation_dimension"),
                "evaluation_checkpoint_sha256": selected_rows[0][1].get(
                    "evaluation_checkpoint_sha256"),
                "replayable_evidence": selected_evidence[0],
                "evidence_utterance": (selected_evidence[0] or {}).get("utterance"),
                "evidence_trace": (selected_evidence[0] or {}).get("trace"),
                "evidence_evaluation": (selected_evidence[0] or {}).get("evaluation"),
                "evidence_communication_interpretation": (
                    selected_evidence[0] or {}).get("communication_interpretation"),
                "evidence_communication_interpretation_source": (
                    selected_evidence[0] or {}).get(
                        "communication_interpretation_source"),
            })
            agent.inner.add_edge_unchecked(agent.agent, "has_self_curriculum_selection", selection)
            for node in selected:
                agent.inner.add_edge_unchecked(selection, "selected_concern", node)
            agent.inner.add_edge_unchecked(selection, "opened_concern", opened)
            agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", opened)
            if inbound is not None:
                agent.inner.add_edge_unchecked(inbound, "has_curriculum_selection", selection)
        goal = _mint_goal(
            agent, "select_curriculum", "submit", int(selection.value),
            inbound=inbound, status="completed",
            selected_count=len(selected), operation=SELF_CURRICULUM_OPERATION)
        if not selected:
            return {"acted": False, "reply": None, "route": "satisfiable",
                    "reason": "selected concern edge is unavailable"}
        if any(not agent.inner.has_node(node) for node in selected):
            return {"acted": False, "reply": None, "route": "satisfiable",
                    "reason": "a selected concern is unavailable"}
        concern_ids = [int(node.value) for node in selected]
        details = []
        for node in selected[:3]:
            attrs = agent.s.node(node)["attrs"]
            details.append(f"#{int(node.value)} ({attrs.get('kind')}): "
                           + " ".join(str(attrs.get("content") or "").split())[:150])
        dimension = (agent.s.node(selected[0])["attrs"].get("evaluation_dimension")
                     if selected else None)
        if dimension:
            reply = (f"I selected {len(selected)} open example(s) for the focused "
                     f"conversation dimension '{dimension}' ({', '.join(details)}). "
                     "I have asked Qwen to help design this next subskill within my "
                     "broader conversation portfolio. This is a curriculum request, "
                     "not a claim that I have learned it; adoption still requires "
                     "independent replay and transfer after reload.")
        else:
            reply = (f"I selected {len(selected)} distinct open conversation concerns "
                     f"from my profile ({', '.join(details)}). I have submitted them "
                     "as one batch for Qwen to identify a reusable capability. This "
                     "is a curriculum request, not a claim that I have learned it; "
                     "adoption still requires independent replay.")
        return {"acted": True, "reply": reply, "route": "satisfiable",
                "selection": int(selection.value), "selected_concerns": concern_ids,
                "goal": goal,
                "opened_concern": int(opened.value) if opened is not None else None,
                "bootstrap": bootstrap,
                "served_by": "self_curriculum:conversation_profile"}
    if target == "rules":
        from domains import self_model as _sm
        rs = [n for n in agent.s.nodes("RuleSummary") if agent.inner.has_node(n)]
        if not rs:
            return {"acted": False, "reply": None, "route": "satisfiable"}
        picked = sorted(rs, key=lambda n: (agent.s.node(n)["attrs"].get("name") or ""))[0]
        at = agent.s.node(picked)["attrs"]
        name = at.get("name")
        # `_describe_rule_summary` opens with "my rule 'X' is ..."; lead with
        # "One of them —" so the named rule reads as fluent prose, no stutter.
        reply = "One of them — " + _sm._describe_rule_summary(at)
        goal = _mint_goal(agent, "name_rule", "name", name, inbound=inbound)
        return {"acted": True, "reply": reply, "route": "satisfiable",
                "goal": goal, "goal_kind": "name_rule",
                "rule_name": name, "served_by": "self_model:rules",
                "note": "named a real held RuleSummary from my own self-model"}
    if target == "organisation":
        from domains import reflective_faculty as _rf
        try:
            state = _rf.reflect("self_organisation", None, agent.s)
            reply = agent._surface_self_state(state)
        except Exception:
            reply = None
        goal = _mint_goal(agent, "report_self", "report", "organisation", inbound=inbound)
        return {"acted": reply is not None, "reply": reply, "route": "satisfiable",
                "goal": goal, "goal_kind": "report_self",
                "served_by": "self_model:self_organisation",
                "note": "answered from my self_organisation faculty over real state"}
    return {"acted": False, "reply": None, "route": "satisfiable"}


def honest_no_world_reply(agent, comp, inbound=None) -> dict:
    """A perception request with no world attached -> the HONEST 'no world to
    perceive' reply (never 'understood'). Mints the Goal (the request became a
    goal) and reports the honest action-space limit."""
    d = comp.dispatch or {}
    pred = (d.get("predicate") or "perceive")
    goal = _mint_goal(agent, "instruction", pred, None, inbound=inbound)
    reply = (f"I took on the goal to {pred} what I perceive, "
             "but I have no world attached to perceive right now.")
    return {"acted": True, "reply": reply, "route": "honest_no_world",
            "goal": goal, "goal_kind": "instruction", "served_by": "host_wiring",
            "note": "honest world-limit: a perception request with no scene attached"}


# --- SENSE OF REFERENCE / HUMOUR — the manifold-conditioned + benign-incongruity senses --------
#
# Mechanical delivery of the two SENSE faculties. The CONTENT is the faculty's own computation (the
# manifold-conditioned reference verdict / the benign-incongruity read); this module only reads it
# back, records the graph event, and speaks the composed reply. No decision over graph state.

def reference_reply(agent, comp_or_text, inbound=None) -> dict:
    """Deliver a manifold-conditioned REFERENCE recognition. Decode the turn against the referent
    codebook, CONDITIONED on the tracked interlocutor's manifold (Build-2 snapshot). Fires ONLY when
    a reference is RECOGNIZED as LIVE for this manifold (a niche allusion whose world is live, or a
    graduated concept) — a plain speech pattern returns reply=None so the normal path handles it.
    Own-name recognition (jabberwock -> Carroll) fires regardless of manifold. Returns the reply."""
    from domains import sense_of_reference as _ref
    text = comp_or_text if isinstance(comp_or_text, str) else getattr(comp_or_text, "raw", "")
    try:
        reg = agent.register()
    except Exception:
        reg = "neutral"

    # OWN NAME — the deepest reference: it is named after Carroll.
    own = None
    try:
        own = _ref.recognize_own_name(text)
    except Exception:
        own = None
    if own is not None:
        reply = own["statement"]
        node = None
        try:
            node = agent.s.add_node("ReferenceRecognition",
                                    {"phrase": own["phrase"], "source": own.get("source"),
                                     "reply": reply,
                                     "own_name": True, "source_kind": "own_name"})
            agent.inner.add_edge_unchecked(agent.agent, "recognized", node)
        except Exception:
            node = None
        return {"acted": True, "reply": reply, "route": "reference", "own_name": True,
                "phrase": own["phrase"], "source": own.get("source"), "node": node,
                "served_by": "sense_of_reference:own_name",
                "note": "recognized my own name as an allusion to Carroll (the deepest reference)"}

    interlocutor = agent._interlocutor_snapshot()
    verdict = None
    try:
        verdict = _ref.decode_reference(interlocutor, text)
    except Exception:
        verdict = None
    if not verdict or not verdict.get("recognized"):
        # no reference, or a plain speech pattern for THIS manifold -> let the normal path answer.
        return {"acted": False, "reply": None, "route": "reference",
                "verdict": (verdict or {}).get("liveness")}
    composed = _ref.compose_reference_reply(verdict, reg)
    reply = composed.get("reply")
    if reply is None:
        return {"acted": False, "reply": None, "route": "reference"}
    node = None
    try:
        node = agent.s.add_node("ReferenceRecognition",
                                {"phrase": verdict["phrase"], "source": verdict.get("source"),
                                 "reply": reply,
                                 "liveness": verdict.get("liveness"),
                                 "manifold_type": verdict.get("manifold_type"),
                                 "compelled": False, "source_kind": "reference"})
        agent.inner.add_edge_unchecked(agent.agent, "recognized", node)
    except Exception:
        node = None
    return {"acted": True, "reply": reply, "route": "reference",
            "phrase": verdict["phrase"], "source": verdict.get("source"),
            "liveness": verdict.get("liveness"), "manifold_type": verdict.get("manifold_type"),
            "compelled": composed.get("compelled", False),
            "is_trigger": composed.get("is_trigger", False), "node": node,
            "served_by": "sense_of_reference",
            "note": "reference-liveness decoded against THIS interlocutor's manifold (collapse "
                    "residual); compelled by no phrase — the agent chooses"}


def humour_reply(agent, comp_or_text, inbound=None) -> dict:
    """Deliver a benign-incongruity HUMOUR recognition. Fires ONLY when the turn is recognized as
    humorous (an incongruity that resolves benignly); responds IN KIND (play along / top it), never
    a literal parse. A non-humorous / hostile turn returns reply=None (normal path). Returns reply."""
    from domains import sense_of_humour as _hum
    text = comp_or_text if isinstance(comp_or_text, str) else getattr(comp_or_text, "raw", "")
    try:
        reg = agent.register()
    except Exception:
        reg = "neutral"
    interlocutor = None
    try:
        interlocutor = agent._interlocutor_snapshot()
    except Exception:
        interlocutor = None
    analysis = None
    try:
        analysis = _hum.detect_humour(text, interlocutor)
    except Exception:
        analysis = None
    if not analysis or not analysis.get("humorous"):
        return {"acted": False, "reply": None, "route": "humour"}
    reply = _hum.compose_in_kind(analysis, reg)
    node = None
    try:
        node = agent.s.add_node("HumourRecognition",
                                {"kind": analysis.get("kind"), "benign": True,
                                 "in_kind": True})
        agent.inner.add_edge_unchecked(agent.agent, "recognized", node)
    except Exception:
        node = None
    return {"acted": True, "reply": reply, "route": "humour", "kind": analysis.get("kind"),
            "benign": analysis.get("benign"), "node": node,
            "served_by": "sense_of_humour",
            "note": "recognized a benign incongruity and responded in kind (not literally)"}


__all__ = ["act_on_instruction", "ask_back", "is_ask_back", "attach_scene",
           "wordplay_reply", "satisfiable_reply", "honest_no_world_reply",
           "reference_reply", "humour_reply"]
