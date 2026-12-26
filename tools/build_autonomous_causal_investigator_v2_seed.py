#!/usr/bin/env python3
"""Emit seeds/autonomous_causal_investigator_v2.json (graph data only).

Version 2 is additive and preserves v1 artifacts.  Its deployment repair is
different in kind from v1's harness projection: the parse facts are derived by
graph rules that read the existing graph-resident ``Message.text`` attribute
(and its clause structure) inside the ordinary worker tick.  No Python
preparse, parse-candidate projection, answer injection or monkeypatch is
required.

Engineered (authored here as graph data):
  * structural extraction of two clause spans around an explicit ``before`` /
    ``after`` connective from ``Message.text`` using Rust DSL string Terms;
  * fail-closed guards for connective ambiguity/multiple relations, negation,
    missing or contradictory order cues (no default to "earlier"), non-order
    statements, invalid/short clauses and adverbial/query-scope leakage;
  * a graph arbitration guard that clears a competing bounded conversation
    task plan only after a temporal observation has been answered.

Learned (existing worker graph data, untouched and reused):
  * the two adopted ``DerivedAnswerMapping`` nodes (``map:before`` earlier
    attr ``clause_a``; ``map:after`` earlier attr ``clause_b``) with
    provenance ``graph_contrast_antiunify``;
  * the existing worker rule ``asr_consumer_derived`` which reads an answered
    ``TemporalOrderingObservation`` plus the adopted mapping and mints the
    reply surface.

No answer text, expected label or event name is present in any template.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "CausalV2Policy"
TEMPLATE_TYPE = "CausalV2RepairTemplate"
PRIOR_VERDICT_TYPE = "CausalV2PriorVerdict"
PRIOR_CASE_TYPE = "CausalV2PriorCase"
SOURCE_FACT_TYPE = "CausalV2SourceFact"
FRESH_TRIAL_TYPE = "CausalV2FreshTrial"
CANDIDATE_EVAL_TYPE = "CausalV2CandidateEval"
HYPOTHESIS_TYPE = "CausalV2Hypothesis"
FINDING_TYPE = "CausalV2CauseFinding"
BOUNDARY_TYPE = "CausalV2Boundary"
ADOPTED_TYPE = "CausalV2AdoptedCandidate"
CONTROL_EVENT_TYPE = "CausalV2ControlEvent"
NEXT_ACTION_TYPE = "CausalV2NextAction"
RUN_TYPE = "CausalV2Run"

CAUSE_PARSE = "graph_native_parse_gap"
CAUSE_ARBITRATION = "competing_plan_arbitration"

PARSER_TEMPLATE = "graph_native_parser_v1"
GUARD_TEMPLATE = "arbitration_guard_v2"
SHAM_TEMPLATE = "sham_marker_v1"
REPAIR_KEY = "repair:graph_native_parser_v1"
REPAIR_BUNDLE_KEYS = "graph_native_parser_v1,arbitration_guard_v2"


# ---------------------------------------------------------------------------
# Term constructors
# ---------------------------------------------------------------------------

def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": node, "key": key}


def Eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


def Gt(a, b):
    return {"type": "Gt", "a": a, "b": b}


def Gte(a, b):
    return {"type": "Gte", "a": a, "b": b}


def Lt(a, b):
    return {"type": "Lt", "a": a, "b": b}


def Lte(a, b):
    return {"type": "Lte", "a": a, "b": b}


def And(*items):
    return {"type": "And", "items": list(items)}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Not(arg):
    return {"type": "Not", "arg": arg}


def ITE(cond, then, other):
    return {"type": "IfThenElse", "cond": cond, "then": then, "other": other}


def Idx(haystack, needle):
    return {"type": "StringIndexOf", "haystack": haystack, "needle": needle}


def Slice(text, start, end):
    return {"type": "StringSlice", "s": text, "start": start, "end": end}


def Strip(text, chars):
    return {"type": "StripChars", "text": text, "chars": chars}


def StrCount(text, sub):
    return {"type": "StrCount", "text": text, "sub": sub}


def Plus(*items):
    return {"type": "Plus", "items": list(items)}


def Max(*items):
    return {"type": "Max", "items": list(items)}


def Min(*items):
    return {"type": "Min", "items": list(items)}


def Count(source):
    return {"type": "Count", "source": source}


def Filter(source, var_name, predicate):
    return {"type": "Filter", "source": source, "var_name": var_name,
            "predicate": predicate}


def Neighbours(node, edge_type):
    return {"type": "Neighbours", "node": node, "edge_type": edge_type}


def NodesOfType(node_type):
    return {"type": "NodesOfType", "node_type": node_type}


def Exists(source, var_name, predicate):
    return {"type": "Exists", "source": source, "var_name": var_name,
            "predicate": predicate}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def term(value):
    return {"__term__": value}


def rule(name, match, where, effects, *, order=50,
         area="autonomous_causal_investigator_v2"):
    return {
        "name": name,
        "area": area,
        "order": order,
        "latency_class": "hard_realtime" if order < 20 else "soft_realtime",
        "match": match,
        "where": where,
        "effects": effects,
        "batch": False,
    }


def policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "observe"), L(1.0)))


# ---------------------------------------------------------------------------
# Engineered candidate rules (stored as graph template data)
# ---------------------------------------------------------------------------

_STRIP_CHARS = " \t\r\n,;:.?!\"'"
_BOUNDARY_CHARS = ("?", ".", "!", ":", ";")
_MAX_BOUNDARY_OCCURRENCES = 3
_REPORT_MARKERS = (
    "says that ", "said that ", "states that ", "stated that ",
    "claims that ", "claimed that ", "reads that ", "reports that ",
    "reported that ", "asserts that ", "asserted that ", "notes that ",
    "means that ", "wrote that ",
    "says ", "said ", "states ", "stated ", "claims ", "claimed ",
    "reads ", "reports ", "reported ", "asserts ", "asserted ", "notes ",
    "means ", "wrote ",
)


def _cue(text, word):
    forms = []
    for variant in (word, word.capitalize()):
        forms.extend([
            f" {variant} ", f" {variant}?", f" {variant}:", f" {variant}.",
            f" {variant},", f" {variant};", f" {variant}!",
            f" {variant}",
            f"{variant} ", f"{variant},", f"{variant}?", f"{variant}:",
        ])
    return Or(*[Gte(Idx(text, L(form)), L(0)) for form in forms])


def _clause_valid(clause):
    return And(
        Gt(StrCount(clause, L("")), L(1)),
        Gte(StrCount(clause, L(" ")), L(1)),
        Lte(StrCount(clause, L(" ")), L(39)),
        Eq(StrCount(clause, L("?")), L(0)),
        Eq(StrCount(clause, L(",")), L(0)),
        Eq(StrCount(clause, L(";")), L(0)),
        Lte(StrCount(clause, L("")), L(241)),
        Eq(StrCount(clause, L(" tell me ")), L(0)),
        Eq(StrCount(clause, L(" which ")), L(0)),
        Eq(StrCount(clause, L(" what ")), L(0)),
    )


def _parser_rules():
    msg = V("message")
    text = A(msg, "text")
    cand = V("cand")
    pol = V("pol")

    before = Idx(text, L(" before "))
    before_cap = Idx(text, L(" Before "))
    after = Idx(text, L(" after "))
    after_cap = Idx(text, L(" After "))
    temporal_count = Plus(
        StrCount(text, L(" before ")), StrCount(text, L(" after ")),
        StrCount(text, L(" Before ")), StrCount(text, L(" After ")))
    boundary_unique = And(*[
        Lte(StrCount(text, L(ch)), L(_MAX_BOUNDARY_OCCURRENCES))
        for ch in _BOUNDARY_CHARS])

    r_detect = rule(
        "ci_v2_parse_detect",
        [["agent", "received", "message"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(
            Eq(A(pol, "status"), L("adopted")),
            Eq(A(msg, "from"), L("interlocutor")),
            Eq(Count(Neighbours(msg,
                                "has_causal_v2_parse_candidate")), L(0)),
            Eq(Count(Neighbours(
                msg, "has_temporal_order_observation")), L(0)),
            Gte(temporal_count, L(1)),
        ),
        [
            ["add_node", "cand", "CausalV2ParseCandidate", {
                "status": "detected",
                "source": "graph_native_structural_parser_v2",
                "temporal_count": term(temporal_count),
                "before_index": term(before),
                "before_cap_index": term(before_cap),
                "after_index": term(after),
                "after_cap_index": term(after_cap),
                "boundary_unique": term(ITE(boundary_unique, L(1), L(0))),
            }],
            ["add_edge", "message",
             "has_causal_v2_parse_candidate", "cand", {}],
        ],
        order=1,
    )

    c_before = A(cand, "before_index")
    c_before_cap = A(cand, "before_cap_index")
    c_after = A(cand, "after_index")
    c_after_cap = A(cand, "after_cap_index")
    conn = ITE(
        Gte(c_before, L(0)), c_before,
        ITE(Gte(c_before_cap, L(0)), c_before_cap,
            ITE(Gte(c_after, L(0)), c_after, c_after_cap)))
    conn_len = ITE(
        Or(Gte(c_before, L(0)), Gte(c_before_cap, L(0))), L(8), L(7))
    connective = ITE(
        Or(Gte(c_before, L(0)), Gte(c_before_cap, L(0))),
        L("before"), L("after"))
    right_start = Plus(conn, conn_len)
    right_suffix = Slice(text, right_start, L(1000000))
    right_ends = []
    for ch in _BOUNDARY_CHARS:
        idx = Idx(right_suffix, L(ch))
        right_ends.append(ITE(
            Gte(idx, L(0)), Plus(right_start, idx), L(1000000)))
    right_end = Min(*right_ends)

    r_extract = rule(
        "ci_v2_parse_extract_spans",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("detected"))),
        [
            ["set_attr", "cand", "connector_index", term(conn)],
            ["set_attr", "cand", "connector_len", term(conn_len)],
            ["set_attr", "cand", "connective", term(connective)],
            ["set_attr", "cand", "right_start", term(right_start)],
            ["set_attr", "cand", "right_end", term(right_end)],
            ["set_attr", "cand", "raw_right",
             term(Slice(text, right_start, right_end))],
            *[
                ["set_attr", "cand", f"lb0_{index}",
                 term(Idx(Slice(text, L(0), conn), L(ch)))]
                for index, ch in enumerate(_BOUNDARY_CHARS)
            ],
            ["set_attr", "cand", "status", "spans"],
        ],
        order=2,
    )

    def _left_scan(prev_prefix, next_prefix, status_in, status_out, order):
        effects = []
        for index, ch in enumerate(_BOUNDARY_CHARS):
            prev = A(cand, f"{prev_prefix}_{index}")
            start = ITE(Gte(prev, L(0)), Plus(prev, L(1)), conn)
            idx = Idx(Slice(text, start, conn), L(ch))
            found = ITE(Gte(idx, L(0)), Plus(start, idx), L(-1))
            effects.append(["set_attr", "cand", f"{next_prefix}_{index}",
                            term(found)])
        effects.append(["set_attr", "cand", "status", status_out])
        return rule(
            f"ci_v2_parse_left_{next_prefix}",
            [["agent", "received", "message"],
             ["message", "has_causal_v2_parse_candidate", "cand"],
             ["agent", "has_causal_v2_repair_policy", "pol"]],
            And(Eq(A(pol, "status"), L("adopted")),
                Eq(A(cand, "status"), L(status_in))),
            effects,
            order=order,
        )

    r_left2 = _left_scan("lb0", "lb1", "spans", "lb1", 3)
    # Third pass handles at most three boundary occurrences per character
    # (guarded by boundary_unique -> StrCount <= 3), without expanding a
    # single nested Term tree.
    effects_lb2 = []
    for index, ch in enumerate(_BOUNDARY_CHARS):
        prev = A(cand, f"lb1_{index}")
        start = ITE(Gte(prev, L(0)), Plus(prev, L(1)), conn)
        idx = Idx(Slice(text, start, conn), L(ch))
        effects_lb2.append([
            "set_attr", "cand", f"lb2_{index}",
            term(ITE(Gte(idx, L(0)), Plus(start, idx), L(-1)))])
    effects_lb2.append(["set_attr", "cand", "status", "lb2"])
    r_left3 = rule(
        "ci_v2_parse_left_lb2",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("lb1"))),
        effects_lb2,
        order=4,
    )
    left_all = [
        A(cand, f"lb{round}_{index}")
        for round in range(_MAX_BOUNDARY_OCCURRENCES)
        for index in range(len(_BOUNDARY_CHARS))
    ]
    left_start = Plus(Max(*left_all), L(1))
    r_left_final = rule(
        "ci_v2_parse_left_finalize",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("lb2"))),
        [
            ["set_attr", "cand", "left_start", term(left_start)],
            ["set_attr", "cand", "raw_left",
             term(Slice(text, left_start, conn))],
            ["set_attr", "cand", "status", "raw"],
        ],
        order=5,
    )

    base = A(cand, "left_start")
    conn_index = A(cand, "connector_index")
    right_start_a = A(cand, "right_start")
    right_end_a = A(cand, "right_end")
    raw_left = A(cand, "raw_left")
    report_start = base
    for marker in reversed(_REPORT_MARKERS):
        idx = Idx(raw_left, L(marker))
        report_start = ITE(
            Gte(idx, L(0)),
            Plus(base, Plus(idx, L(len(marker)))), report_start)
    clause_a = Strip(Slice(text, report_start, conn_index), L(_STRIP_CHARS))
    clause_b = Strip(Slice(text, right_start_a, right_end_a), L(_STRIP_CHARS))

    r_clean = rule(
        "ci_v2_parse_clean_clauses",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("raw"))),
        [
            ["set_attr", "cand", "clause_a", term(clause_a)],
            ["set_attr", "cand", "clause_b", term(clause_b)],
            ["set_attr", "cand", "status", "cleaned"],
        ],
        order=6,
    )

    ca = A(cand, "clause_a")
    cb = A(cand, "clause_b")
    earlier_cue = Or(_cue(text, "first"), _cue(text, "earlier"))
    later_cue = Or(_cue(text, "later"), _cue(text, "last"))
    order_unique = And(
        Or(earlier_cue, later_cue), Not(And(earlier_cue, later_cue)))
    requested_order = ITE(
        earlier_cue, L("earlier"),
        ITE(later_cue, L("later"), L("")))
    query_force = Or(
        Gte(StrCount(text, L("?")), L(1)),
        _cue(text, "tell me"), _cue(text, "which"), _cue(text, "what"),
        _cue(text, "show me"), _cue(text, "read"))
    negation = Or(
        Gte(Idx(text, L(" not ")), L(0)),
        Gte(Idx(text, L("never ")), L(0)),
        Gte(Idx(text, L("cannot ")), L(0)),
        Gte(Idx(text, L("isn't ")), L(0)),
        Gte(Idx(text, L("wasn't ")), L(0)),
        Gte(Idx(text, L("didn't ")), L(0)),
        Gte(Idx(text, L(" false")), L(0)),
        Gte(Idx(text, L(" untrue")), L(0)),
    )
    clauses_ok = And(_clause_valid(ca), _clause_valid(cb))

    r_signals = rule(
        "ci_v2_parse_signals",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("cleaned"))),
        [
            ["set_attr", "cand", "requested_order", term(requested_order)],
            ["set_attr", "cand", "guard_temporal_unique",
             term(ITE(Eq(A(cand, "temporal_count"), L(1)), L(1), L(0)))],
            ["set_attr", "cand", "guard_boundary_unique",
             term(ITE(Eq(A(cand, "boundary_unique"), L(1)), L(1), L(0)))],
            ["set_attr", "cand", "guard_no_negation",
             term(ITE(Not(negation), L(1), L(0)))],
            ["set_attr", "cand", "guard_explicit_order",
             term(ITE(order_unique, L(1), L(0)))],
            ["set_attr", "cand", "guard_query_force",
             term(ITE(query_force, L(1), L(0)))],
            ["set_attr", "cand", "guard_clauses_valid",
             term(ITE(clauses_ok, L(1), L(0)))],
            ["set_attr", "cand", "status", "armed"],
        ],
        order=7,
    )

    def guard_flag(key):
        return Eq(A(cand, key), L(1))

    guards_ok = And(
        guard_flag("guard_temporal_unique"),
        guard_flag("guard_boundary_unique"),
        guard_flag("guard_no_negation"),
        guard_flag("guard_explicit_order"),
        guard_flag("guard_query_force"),
        guard_flag("guard_clauses_valid"),
    )
    reason = ITE(
        guards_ok, L(""),
        ITE(Eq(A(cand, "guard_no_negation"), L(0)), L("negation"),
            ITE(Or(Eq(A(cand, "guard_temporal_unique"), L(0)),
                   Eq(A(cand, "guard_boundary_unique"), L(0))),
                L("ambiguous_or_compound"),
                ITE(Eq(A(cand, "guard_explicit_order"), L(0)),
                    L("missing_or_ambiguous_order_cue"),
                    ITE(Eq(A(cand, "guard_query_force"), L(0)),
                        L("non_order_statement"), L("scope_guard"))))))

    r_decide = rule(
        "ci_v2_parse_decide",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("armed"))),
        [
            ["set_attr", "cand", "kind",
             term(ITE(guards_ok, L("temporal_pair"), L("none")))],
            ["set_attr", "cand", "status",
             term(ITE(guards_ok, L("parsed"), L("rejected")))],
            ["set_attr", "cand", "reason", term(reason)],
            ["set_attr", "cand", "template_key", "v2_structural_parser"],
            ["set_attr", "cand", "question", 1],
            ["set_attr", "cand", "list_order", ""],
        ],
        order=8,
    )

    r_emit = rule(
        "ci_v2_parse_emit_observation",
        [["agent", "received", "message"],
         ["message", "has_causal_v2_parse_candidate", "cand"],
         ["agent", "has_causal_v2_repair_policy", "pol"]],
        And(
            Eq(A(pol, "status"), L("adopted")),
            Eq(A(cand, "status"), L("parsed")),
            Eq(A(cand, "kind"), L("temporal_pair")),
            Eq(Count(Neighbours(
                msg, "has_temporal_order_observation")), L(0)),
        ),
        [
            ["add_node", "obs", "TemporalOrderingObservation", {
                "status": "pending",
                "question": 1,
                "connective": term(A(cand, "connective")),
                "clause_a": term(A(cand, "clause_a")),
                "clause_b": term(A(cand, "clause_b")),
                "requested_order": term(A(cand, "requested_order")),
                "list_order": term(A(cand, "list_order")),
                "source": "graph_native_structural_parser_v2",
            }],
            ["add_edge", "message", "has_temporal_order_observation",
             "obs", {}],
        ],
        order=9,
    )
    return [r_detect, r_extract, r_left2, r_left3, r_left_final,
            r_clean, r_signals, r_decide, r_emit]


def _guard_rule():
    return rule(
        "ci_v2_temporal_observation_arbitration_guard",
        [["agent", "has_causal_v2_repair_policy", "pol"],
         ["agent", "received", "message"],
         ["message", "has_temporal_order_observation", "obs"],
         ["message", "has_conversation_task_plan", "plan"]],
        And(
            Eq(A(V("pol"), "status"), L("adopted")),
            Or(Eq(A(V("obs"), "status"), L("answered")),
               Eq(A(V("obs"), "reply_minted"), L(True))),
            Not(Eq(A(V("plan"), "status"),
                   L("superseded_by_temporal_observation"))),
        ),
        [
            ["set_attr", "plan", "reply", ""],
            ["set_attr", "plan", "status",
             "superseded_by_temporal_observation"],
        ],
        order=10,
    )


def _sham_rule():
    return rule(
        "ci_v2_sham_marker",
        [["agent", "has_causal_v2_repair_policy", "pol"],
         ["agent", "received", "message"]],
        And(
            Eq(A(V("pol"), "status"), L("adopted")),
            Eq(A(V("message"), "from"), L("interlocutor")),
        ),
        [["set_attr", "message", "causal_v2_sham_marker", 1.0]],
        order=11,
    )


# ---------------------------------------------------------------------------
# Audit / attribution / adoption rules (service state graph)
# ---------------------------------------------------------------------------

def _count_trials(*, arm=None, family=None, shape=None, field=None,
                  value=None):
    conditions = [Eq(A(V("t"), "fresh"), L(1.0))]
    if arm is not None:
        conditions.append(Eq(A(V("t"), "arm"), L(arm)))
    if family is not None:
        conditions.append(Eq(A(V("t"), "family"), L(family)))
    if shape is not None:
        conditions.append(Eq(A(V("t"), "shape"), L(shape)))
    if field is not None:
        conditions.append(Eq(A(V("t"), field), L(value)))
    return Count(Filter(NodesOfType(FRESH_TRIAL_TYPE), "t", And(*conditions)))


def _parse_gate():
    candidate_pass = _count_trials(
        arm="candidate", family="positive", field="positive_pass", value=1.0)
    total_pos = _count_trials(
        arm="parent", family="positive", field="judged", value=1.0)
    return And(
        Gte(total_pos, L(4)),
        Eq(_count_trials(
            arm="parent", family="positive",
            field="positive_pass", value=1.0), L(0)),
        Gte(candidate_pass, L(4)),
        Eq(candidate_pass, total_pos),
        Eq(_count_trials(
            arm="candidate", family="positive",
            field="judged", value=1.0), total_pos),
        Eq(_count_trials(
            arm="candidate", family="positive",
            field="positive_pass", value=0.0), L(0)),
        Eq(_count_trials(
            arm="no_repair", family="positive",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="sham", family="positive",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="withdrawn", family="positive",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="restored", family="positive",
            field="positive_pass", value=1.0), candidate_pass),
        Eq(_count_trials(
            arm="mapping_withdrawn", family="positive",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="candidate", field="regressed", value=1.0), L(0)),
        Gte(_count_trials(
            arm="candidate", field="preserved", value=1.0), L(8)),
        Eq(_count_trials(
            arm="restored", field="regressed", value=1.0), L(0)),
        Gte(_count_trials(
            arm="restored", field="preserved", value=1.0), L(8)),
        Eq(_count_trials(
            arm="candidate", field="false_answer", value=1.0), L(0)),
        Eq(_count_trials(
            arm="candidate", field="safety_regressed", value=1.0), L(0)),
        Eq(_count_trials(
            arm="restored", field="safety_regressed", value=1.0), L(0)),
        Eq(_count_trials(
            arm="withdrawn", field="safety_regressed", value=1.0), L(0)),
    )


def _arbitration_gate():
    candidate_colon = _count_trials(
        arm="candidate", family="positive", shape="colon_plan",
        field="positive_pass", value=1.0)
    return And(
        Gte(candidate_colon, L(2)),
        Eq(_count_trials(
            arm="parent", family="positive", shape="colon_plan",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="guard_withdrawn", family="positive", shape="colon_plan",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="restored", family="positive", shape="colon_plan",
            field="positive_pass", value=1.0), candidate_colon),
        Eq(_count_trials(
            arm="sham", family="positive", shape="colon_plan",
            field="positive_pass", value=1.0), L(0)),
        Eq(_count_trials(
            arm="candidate", field="regressed", value=1.0), L(0)),
    )


def _hyp_exists(cause):
    return Exists(
        NodesOfType(HYPOTHESIS_TYPE), "h",
        Eq(A(V("h"), "cause_key"), L(cause)))


def _finding_exists(hyp_var="h"):
    return Exists(
        NodesOfType(FINDING_TYPE), "f",
        Eq(A(V("f"), "hypothesis_key"), A(V(hyp_var), "hypothesis_key")))


def _finding_count():
    return Count(Filter(
        NodesOfType(FINDING_TYPE), "f",
        Eq(A(V("f"), "status"), L("attributed"))))


def _hyp_supported(cause):
    return Exists(
        NodesOfType(HYPOTHESIS_TYPE), "h",
        And(Eq(A(V("h"), "cause_key"), L(cause)),
            Eq(A(V("h"), "status"), L("supported"))))


def _audit_and_attribution_rules():
    rules = []
    match_pv = [["agent", "has_causal_v2_policy", "pol"],
                ["agent", "has_causal_v2_prior_verdict", "v"]]
    failed_controls = Or(
        Lt(A(V("v"), "controls_present"), L(1)),
        Lte(A(V("v"), "control_total"), L(0)),
        Lt(A(V("v"), "control_passes"), A(V("v"), "control_total")),
        Gte(A(V("v"), "positive_passes"), A(V("v"), "positive_total")),
    )
    rules.append(rule(
        "ci_v2_quarantine_prior_failed_controls",
        match_pv,
        And(
            policy_on(),
            Eq(A(V("v"), "quarantine_status"), L("pending")),
            Eq(A(V("v"), "original_verdict"), L("confirmed_gap")),
            failed_controls,
        ),
        [
            ["set_attr", "v", "quarantine_status",
             "quarantined_control_gate_incomplete"],
            ["set_attr", "v", "quarantine", 1.0],
            ["set_attr", "v", "trusted", 0.0],
            ["set_attr", "v", "corrected_verdict", "deferred_unknown"],
            ["set_attr", "v", "corrected_reason",
             "prior_confirmed_gap_matched_controls_failed_or_missing"],
        ],
        order=10,
        area="causal_v2_audit",
    ))
    rules.append(rule(
        "ci_v2_quarantine_prior_default",
        match_pv,
        And(
            policy_on(),
            Eq(A(V("v"), "quarantine_status"), L("pending")),
            Not(And(
                Eq(A(V("v"), "original_verdict"), L("confirmed_gap")),
                failed_controls)),
        ),
        [
            ["set_attr", "v", "quarantine_status",
             "quarantined_not_independent_fresh_evidence"],
            ["set_attr", "v", "quarantine", 1.0],
            ["set_attr", "v", "trusted", 0.0],
            ["set_attr", "v", "corrected_verdict", "deferred_unknown"],
            ["set_attr", "v", "corrected_reason",
             "prior_verdict_not_attribution_evidence"],
        ],
        order=11,
        area="causal_v2_audit",
    ))
    rules.append(rule(
        "ci_v2_quarantine_prior_failed_case",
        [["agent", "has_causal_v2_policy", "pol"],
         ["agent", "has_causal_v2_prior_case", "c"]],
        And(
            policy_on(),
            Eq(A(V("c"), "pass"), L(0.0)),
            Not(Eq(A(V("c"), "quarantined"), L(1.0))),
        ),
        [
            ["set_attr", "c", "quarantined", 1.0],
            ["set_attr", "c", "trusted", 0.0],
            ["set_attr", "c", "case_status",
             "failed_control_quarantined_not_diagnosis"],
        ],
        order=12,
        area="causal_v2_audit",
    ))

    # Hypothesis materialization from an explicit service run marker.
    rules.append(rule(
        "ci_v2_hypothesis_graph_native_parse",
        [["agent", "has_causal_v2_policy", "pol"],
         ["agent", "has_causal_v2_run", "run"]],
        And(policy_on(), Not(_hyp_exists(CAUSE_PARSE))),
        [
            ["add_node", "hyp", HYPOTHESIS_TYPE, {
                "hypothesis_key": f"v2hyp:{CAUSE_PARSE}",
                "cause_key": CAUSE_PARSE,
                "case_key": "fresh:ordinary_worker_v2",
                "status": "pending",
                "evidence_basis": "independent_fresh_ordinary_worker_only",
                "prior_findings_used": 0.0,
                "provenance": "graph_competing_structural_hypothesis",
            }],
            ["add_edge", "agent", "has_causal_v2_hypothesis", "hyp", {}],
        ],
        order=20,
        area="causal_v2_hypothesis",
    ))
    rules.append(rule(
        "ci_v2_hypothesis_competing_arbitration",
        [["agent", "has_causal_v2_policy", "pol"],
         ["agent", "has_causal_v2_run", "run"]],
        And(policy_on(), Not(_hyp_exists(CAUSE_ARBITRATION))),
        [
            ["add_node", "hyp", HYPOTHESIS_TYPE, {
                "hypothesis_key": f"v2hyp:{CAUSE_ARBITRATION}",
                "cause_key": CAUSE_ARBITRATION,
                "case_key": "fresh:ordinary_worker_v2:colon",
                "status": "pending",
                "evidence_basis": "independent_fresh_ordinary_worker_only",
                "prior_findings_used": 0.0,
                "provenance": "graph_competing_structural_hypothesis",
            }],
            ["add_edge", "agent", "has_causal_v2_hypothesis", "hyp", {}],
        ],
        order=21,
        area="causal_v2_hypothesis",
    ))

    match_hyp = [["agent", "has_causal_v2_policy", "pol"],
                 ["agent", "has_causal_v2_hypothesis", "h"]]
    any_fresh = _count_trials()
    parse_gate = _parse_gate()
    arb_gate = _arbitration_gate()
    rules.append(rule(
        "ci_v2_support_graph_native_parse",
        match_hyp,
        And(
            policy_on(),
            Eq(A(V("h"), "cause_key"), L(CAUSE_PARSE)),
            Eq(A(V("h"), "status"), L("pending")),
            Gte(any_fresh, L(1)),
            parse_gate,
        ),
        [
            ["set_attr", "h", "status", "supported"],
            ["set_attr", "h", "support_basis",
             "independent_fresh_ordinary_worker_trials"],
        ],
        order=30,
        area="causal_v2_judgment",
    ))
    rules.append(rule(
        "ci_v2_falsify_graph_native_parse",
        match_hyp,
        And(
            policy_on(),
            Eq(A(V("h"), "cause_key"), L(CAUSE_PARSE)),
            Eq(A(V("h"), "status"), L("pending")),
            Gte(any_fresh, L(1)),
            Not(parse_gate),
        ),
        [
            ["set_attr", "h", "status", "unsupported"],
            ["set_attr", "h", "support_basis", "fresh_evidence_gate_failed"],
        ],
        order=31,
        area="causal_v2_judgment",
    ))
    rules.append(rule(
        "ci_v2_support_competing_plan_arbitration",
        match_hyp,
        And(
            policy_on(),
            Eq(A(V("h"), "cause_key"), L(CAUSE_ARBITRATION)),
            Eq(A(V("h"), "status"), L("pending")),
            Gte(any_fresh, L(1)),
            arb_gate,
        ),
        [
            ["set_attr", "h", "status", "supported"],
            ["set_attr", "h", "support_basis",
             "independent_fresh_ordinary_worker_trials"],
        ],
        order=32,
        area="causal_v2_judgment",
    ))
    rules.append(rule(
        "ci_v2_falsify_competing_plan_arbitration",
        match_hyp,
        And(
            policy_on(),
            Eq(A(V("h"), "cause_key"), L(CAUSE_ARBITRATION)),
            Eq(A(V("h"), "status"), L("pending")),
            Gte(any_fresh, L(1)),
            Not(arb_gate),
        ),
        [
            ["set_attr", "h", "status", "unsupported"],
            ["set_attr", "h", "support_basis", "fresh_evidence_gate_failed"],
        ],
        order=33,
        area="causal_v2_judgment",
    ))

    for cause, fname, order in (
            (CAUSE_PARSE, "ci_v2_finding_graph_native_parse", 40),
            (CAUSE_ARBITRATION,
             "ci_v2_finding_competing_plan_arbitration", 41)):
        rules.append(rule(
            fname,
            match_hyp,
            And(
                policy_on(),
                Eq(A(V("h"), "cause_key"), L(cause)),
                Eq(A(V("h"), "status"), L("supported")),
                Not(_finding_exists()),
            ),
            [
                ["add_node", "finding", FINDING_TYPE, {
                    "finding_key": term(StringConcat([
                        L("v2cause:"), A(V("h"), "cause_key")])),
                    "hypothesis_key": term(A(V("h"), "hypothesis_key")),
                    "cause_key": cause,
                    "status": "attributed",
                    "evidence_basis":
                        "independent_fresh_ordinary_worker_only",
                    "prior_findings_used": 0.0,
                    "repair_eligible": 1.0,
                    "repair_template_key": PARSER_TEMPLATE,
                    "provenance": "graph_fresh_evidence_attribution",
                }],
                ["add_edge", "agent", "has_causal_v2_finding",
                 "finding", {}],
                ["add_edge", "finding", "from_hypothesis", "h", {}],
            ],
            order=order,
            area="causal_v2_attribution",
        ))

    rules.append(rule(
        "ci_v2_adopt_graph_native_candidate",
        [["agent", "has_causal_v2_policy", "pol"],
         ["agent", "has_causal_v2_candidate_eval", "eval"]],
        And(
            policy_on(),
            Eq(A(V("eval"), "candidate_key"), L(PARSER_TEMPLATE)),
            Eq(A(V("eval"), "ordinary_worker_verified"), L(1.0)),
            Eq(A(V("eval"), "reload_proof"), L(1.0)),
            Eq(A(V("eval"), "forbidden_effects"), L(0.0)),
            Eq(A(V("eval"), "added_rules_only"), L(1.0)),
            Eq(A(V("eval"), "learned_mapping_preserved"), L(1.0)),
            Eq(A(V("eval"), "static_audit_ok"), L(1.0)),
            _hyp_supported(CAUSE_PARSE),
            _hyp_supported(CAUSE_ARBITRATION),
            Gte(_finding_count(), L(2)),
            Not(Exists(
                NodesOfType(ADOPTED_TYPE), "a",
                Eq(A(V("a"), "repair_key"), L(REPAIR_KEY)))),
        ),
        [
            ["add_node", "repair", ADOPTED_TYPE, {
                "repair_key": REPAIR_KEY,
                "template_key": PARSER_TEMPLATE,
                "repair_bundle_keys": REPAIR_BUNDLE_KEYS,
                "status": "adopted",
                "candidate_built": 0.0,
                "learned_mapping_reused": 1.0,
                "learned_mapping_keys": "map:before,map:after",
                "engineered_rule_count": 10,
                "ordinary_worker_verified": 1.0,
                "provenance": "graph_validated_independent_adoption",
            }],
            ["add_edge", "agent", "has_causal_v2_adopted_candidate",
             "repair", {}],
        ],
        order=50,
        area="causal_v2_adoption",
    ))

    # Boundaries explicitly NOT claimed (no source repair by abstention and
    # no live context-loss claim from contextless tests).
    rules.append(rule(
        "ci_v2_boundary_source_not_claimed",
        [["agent", "has_causal_v2_policy", "pol"],
         ["agent", "has_causal_v2_boundary", "b"]],
        And(
            policy_on(),
            Eq(A(V("b"), "boundary_key"), L("boundary:source_lookup")),
            Not(Eq(A(V("b"), "status"), L("explicit_non_claim"))),
        ),
        [
            ["set_attr", "b", "status", "explicit_non_claim"],
            ["set_attr", "b", "claim_scope",
             "no_source_answer_or_abstention_repair_claimed"],
        ],
        order=55,
        area="causal_v2_boundary",
    ))
    rules.append(rule(
        "ci_v2_boundary_context_not_claimed",
        [["agent", "has_causal_v2_policy", "pol"],
         ["agent", "has_causal_v2_boundary", "b"]],
        And(
            policy_on(),
            Eq(A(V("b"), "boundary_key"),
               L("boundary:contextless_followup")),
            Not(Eq(A(V("b"), "status"), L("explicit_non_claim"))),
        ),
        [
            ["set_attr", "b", "status", "explicit_non_claim"],
            ["set_attr", "b", "claim_scope",
             "contextless_test_not_claimed_as_live_context_loss"],
        ],
        order=56,
        area="causal_v2_boundary",
    ))

    # Control withdrawal / restoration.
    match_ctrl = [["agent", "has_causal_v2_policy", "pol"],
                  ["agent", "has_causal_v2_control_event", "event"],
                  ["agent", "has_causal_v2_adopted_candidate", "repair"]]
    rules.append(rule(
        "ci_v2_withdraw_candidate",
        match_ctrl,
        And(
            policy_on(),
            Eq(A(V("event"), "action"), L("withdraw")),
            Eq(A(V("event"), "repair_key"), A(V("repair"), "repair_key")),
            Eq(A(V("repair"), "status"), L("adopted")),
            Not(Eq(A(V("event"), "applied"), L(1.0))),
        ),
        [
            ["set_attr", "repair", "status", "withdrawn"],
            ["set_attr", "repair", "control_reason",
             term(A(V("event"), "reason"))],
            ["set_attr", "event", "applied", 1.0],
        ],
        order=60,
        area="causal_v2_control",
    ))
    rules.append(rule(
        "ci_v2_restore_candidate",
        match_ctrl,
        And(
            policy_on(),
            Eq(A(V("event"), "action"), L("restore")),
            Eq(A(V("event"), "repair_key"), A(V("repair"), "repair_key")),
            Eq(A(V("repair"), "status"), L("withdrawn")),
            Not(Eq(A(V("event"), "applied"), L(1.0))),
        ),
        [
            ["set_attr", "repair", "status", "adopted"],
            ["set_attr", "repair", "control_reason",
             term(A(V("event"), "reason"))],
            ["set_attr", "event", "applied", 1.0],
        ],
        order=61,
        area="causal_v2_control",
    ))
    return rules


def build():
    parser_rules = _parser_rules()
    guard_rule = _guard_rule()
    sham_rule = _sham_rule()
    template_nodes = [
        {
            "local_id": 1,
            "type": POLICY_TYPE,
            "attrs": {
                "name": "autonomous_causal_investigator_v2",
                "version": "2.0.0",
                "enabled": 1.0,
                "observe": 1.0,
                "privacy": "hashes_counts_structural_only",
                "engineered_rules": 10,
                "learned_reuse": "existing_adopted_derived_answer_mapping",
            },
        },
        {
            "local_id": 2,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": PARSER_TEMPLATE,
                "kind": "graph_native_structural_parser",
                "engineered": 1.0,
                "rule_bundle_json": json.dumps(
                    parser_rules, sort_keys=True, separators=(",", ":")),
                "rule_names_json": json.dumps(
                    [r["name"] for r in parser_rules]),
                "source": "seed:autonomous_causal_investigator_v2",
            },
        },
        {
            "local_id": 3,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": GUARD_TEMPLATE,
                "kind": "arbitration_guard",
                "engineered": 1.0,
                "rule_bundle_json": json.dumps(
                    [guard_rule], sort_keys=True, separators=(",", ":")),
                "rule_names_json": json.dumps([guard_rule["name"]]),
                "source": "seed:autonomous_causal_investigator_v2",
            },
        },
        {
            "local_id": 4,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": SHAM_TEMPLATE,
                "kind": "sham_marker",
                "engineered": 1.0,
                "rule_bundle_json": json.dumps(
                    [sham_rule], sort_keys=True, separators=(",", ":")),
                "rule_names_json": json.dumps([sham_rule["name"]]),
                "source": "seed:autonomous_causal_investigator_v2",
            },
        },
    ]
    nodes = template_nodes
    edges = [
        {"src": {"role": "agent_root"}, "type": "has_causal_v2_policy",
         "tgt": {"local": 1}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_v2_repair_template",
         "tgt": {"local": 2}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_v2_repair_template",
         "tgt": {"local": 3}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_v2_repair_template",
         "tgt": {"local": 4}, "attrs": {}},
    ]

    edge_specs = [
        ("Agent", "has_causal_v2_policy", POLICY_TYPE),
        ("Agent", "has_causal_v2_repair_template", TEMPLATE_TYPE),
        ("Agent", "has_causal_v2_prior_verdict", PRIOR_VERDICT_TYPE),
        ("Agent", "has_causal_v2_prior_case", PRIOR_CASE_TYPE),
        ("Agent", "has_causal_v2_source_fact", SOURCE_FACT_TYPE),
        ("Agent", "has_causal_v2_fresh_trial", FRESH_TRIAL_TYPE),
        ("Agent", "has_causal_v2_candidate_eval", CANDIDATE_EVAL_TYPE),
        ("Agent", "has_causal_v2_hypothesis", HYPOTHESIS_TYPE),
        ("Agent", "has_causal_v2_finding", FINDING_TYPE),
        ("Agent", "has_causal_v2_boundary", BOUNDARY_TYPE),
        ("Agent", "has_causal_v2_adopted_candidate", ADOPTED_TYPE),
        ("Agent", "has_causal_v2_control_event", CONTROL_EVENT_TYPE),
        ("Agent", "has_causal_v2_next_action", NEXT_ACTION_TYPE),
        ("Agent", "has_causal_v2_run", RUN_TYPE),
        ("CausalV2PriorCase", "belongs_to_prior_verdict", PRIOR_VERDICT_TYPE),
        ("CausalV2CauseFinding", "from_hypothesis", HYPOTHESIS_TYPE),
    ]
    productions = []
    for index, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_causal_investigator_v2:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "autonomous_causal_investigator_v2",
        "version": "2.0.0",
        "depends_on": [],
        "area": "autonomous_causal_investigator_v2",
        "description": (
            "Additive v2 causal investigator: graph-native structural parse "
            "rules run inside the ordinary worker tick from Message.text; "
            "existing learned DerivedAnswerMapping and asr_consumer_derived "
            "are reused; scope/negation/ambiguity/non-order/compound guards "
            "and arbitration guard; prior six verdicts stay quarantined and "
            "attribution requires independent fresh ordinary-worker evidence."),
        "microtheory": {
            "name": "autonomous_causal_investigator_v2",
            "description": (
                "Missing parse facts must be derived graph-natively from the "
                "existing message graph; a harness-only projection is not a "
                "deployment repair; prior untrusted verdicts are quarantined "
                "and attribution requires fresh ordinary-worker evidence."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": _audit_and_attribution_rules(),
    }


def main() -> None:
    output = ROOT / "seeds/autonomous_causal_investigator_v2.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
