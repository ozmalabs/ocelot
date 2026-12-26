#!/usr/bin/env python3
"""Emit seeds/autonomous_causal_investigator_v3.json (graph data only).

Version 3 is additive.  It preserves every v1/v2 file and combines the
validated v2 parser + arbitration guard with a graph-native session partition:

  * message/observation/reply session stamping from the graph-resident
    ``LocalCueQuery``/``LocalCueStatement`` session id or the current
    ``active_persistent_conversation_id``;
  * fail-closed redaction and unbinding of cross-session temporal follow-up
    observations (event clauses cleared, binding edges removed, observation
    blocked, cross-session ``follows_turn`` cut);
  * same-session later-followup restoration by binding the current turn to the
    latest answered observation of the SAME session only;
  * scoped session guards added to existing temporal consumers.  The original
    consumer bodies/effects (including the learned ``DerivedAnswerMapping``
    answer construction) are preserved verbatim; only their ``where`` clause is
    augmented with engineered session-equality guards.

Learned graph data reused unchanged: the adopted ``DerivedAnswerMapping``
nodes (``map:before``/``map:after``) and the original consumer answer text
construction.  The candidate checkpoint keeps the full parent graph, mapping
nodes and ledger untouched.  No answer text, expected label, event name or
Python runtime code is present in the seed.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "CausalV3Policy"
TEMPLATE_TYPE = "CausalV3RepairTemplate"
CANDIDATE_EVAL_TYPE = "CausalV3CandidateEval"
FRESH_TRIAL_TYPE = "CausalV3FreshTrial"
SESSION_GATE_TYPE = "CausalV3SessionLeakGate"
ADOPTED_TYPE = "CausalV3AdoptedCandidate"
CONTROL_EVENT_TYPE = "CausalV3ControlEvent"
RUN_TYPE = "CausalV3Run"

SESSION_TEMPLATE = "session_partition_v3"
GUARD_TEMPLATE = "session_consumer_guard_v3"
REPAIR_KEY = "repair:session_partition_v3"
REPAIR_BUNDLE_KEYS = (
    "graph_native_parser_v1,arbitration_guard_v2,session_partition_v3,"
    "session_consumer_guard_v3")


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


def StrCount(text, sub):
    return {"type": "StrCount", "text": text, "sub": sub}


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


def Argmax(source, var_name, value):
    return {"type": "Argmax", "source": source, "var_name": var_name,
            "value": value}


def TypeOf(node):
    return {"type": "TypeOf", "node": node}


def term(value):
    return {"__term__": value}


def rule(name, match, where, effects, *, order=50,
         area="autonomous_causal_investigator_v3"):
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


def policy_on(var="spol"):
    return And(Eq(A(V(var), "enabled"), L(1.0)),
               Eq(A(V(var), "observe"), L(1.0)),
               Eq(A(V(var), "status"), L("adopted")))


_LATER_CUES = (" later ", " later?", " later.", " later,", " later!",
               " later", "later ", " last ", " last?", " last.", " last,",
               " last!", " last", "last ")


def _later_cue(text):
    return Or(*[Gte(Idx(text, L(form)), L(0)) for form in _LATER_CUES])


def _session_guard_observation():
    agent = V("agent")
    message = V("message")
    obs = V("observation")
    return And(
        Eq(A(message, "session_stamped"), L(1)),
        Eq(A(obs, "session_stamped"), L(1)),
        Eq(A(obs, "session_id"), A(message, "session_id")),
        Eq(A(message, "session_id"),
           A(agent, "active_persistent_conversation_id")),
        Not(Eq(A(obs, "session_partition_mismatch"), L(1))),
        Gt(StrCount(A(obs, "clause_a"), L("")), L(1)),
        Gt(StrCount(A(obs, "clause_b"), L("")), L(1)),
    )


def _session_guard_prior_turn():
    message = V("message")
    prior_message = V("prior_message")
    prior_observation = V("prior_observation")
    return And(
        Eq(A(message, "session_stamped"), L(1)),
        Eq(A(prior_message, "session_stamped"), L(1)),
        Eq(A(prior_observation, "session_stamped"), L(1)),
        Eq(A(message, "session_id"),
           A(V("agent"), "active_persistent_conversation_id")),
        Eq(A(message, "session_id"), A(prior_message, "session_id")),
        Eq(A(prior_observation, "session_id"), A(message, "session_id")),
    )


def _session_rules():
    agent = V("agent")
    message = V("message")
    msg_text = A(message, "text")
    spol = V("spol")
    obs = V("obs")
    prior_obs = V("prior_obs")
    prior_msg = V("prior_msg")
    q = V("q")
    s = V("s")

    r_stamp_q = rule(
        "ci_v3_stamp_message_session_from_cue",
        [["q", "from_message", "message"]],
        And(Eq(TypeOf(q), L("LocalCueQuery")),
            Not(Eq(A(message, "session_stamped"), L(1))),
            Eq(A(message, "from"), L("interlocutor")),
            Gt(StrCount(A(q, "session_id"), L("")), L(1))),
        [["set_attr", "message", "session_id",
          term(A(q, "session_id"))],
         ["set_attr", "message", "session_stamped", 1],
         ["set_attr", "message", "session_partition_source",
          "local_cue_query"]],
        order=20,
    )
    r_stamp_s = rule(
        "ci_v3_stamp_message_session_from_statement",
        [["s", "from_message", "message"]],
        And(Eq(TypeOf(s), L("LocalCueStatement")),
            Not(Eq(A(message, "session_stamped"), L(1))),
            Eq(A(message, "from"), L("interlocutor")),
            Gt(StrCount(A(s, "session_id"), L("")), L(1))),
        [["set_attr", "message", "session_id",
          term(A(s, "session_id"))],
         ["set_attr", "message", "session_stamped", 1],
         ["set_attr", "message", "session_partition_source",
          "local_cue_statement"]],
        order=20,
    )
    latest_interlocutor = Argmax(
        Filter(NodesOfType("Message"), "m",
               Eq(A(V("m"), "from"), L("interlocutor"))),
        "m", V("m"))
    r_stamp_latest = rule(
        "ci_v3_stamp_message_session_from_active_latest",
        [["agent", "received", "message"]],
        And(Eq(A(message, "from"), L("interlocutor")),
            Not(Eq(A(message, "session_stamped"), L(1))),
            Eq(message, latest_interlocutor),
            Gt(StrCount(A(agent, "active_persistent_conversation_id"),
                        L("")), L(1))),
        [["set_attr", "message", "session_id",
          term(A(agent, "active_persistent_conversation_id"))],
         ["set_attr", "message", "session_stamped", 1],
         ["set_attr", "message", "session_partition_source",
          "active_session_latest"]],
        order=20,
    )
    r_stamp_obs = rule(
        "ci_v3_stamp_observation_session",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["message", "has_temporal_order_observation", "obs"]],
        And(policy_on(),
            Eq(A(message, "session_stamped"), L(1)),
            Not(Eq(A(obs, "session_stamped"), L(1)))),
        [["set_attr", "obs", "session_id",
          term(A(message, "session_id"))],
         ["set_attr", "obs", "session_stamped", 1],
         ["set_attr", "obs", "session_partition_source",
          "message_session"]],
        order=21,
    )
    r_part_derived = rule(
        "ci_v3_partition_cross_session_derived_redact",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["message", "has_temporal_order_observation", "obs"],
         ["obs", "derived_from_temporal_observation", "prior_obs"]],
        And(policy_on(),
            Eq(A(message, "session_stamped"), L(1)),
            Eq(A(obs, "session_stamped"), L(1)),
            Eq(A(prior_obs, "session_stamped"), L(1)),
            Or(Not(Eq(A(obs, "session_id"), A(prior_obs, "session_id"))),
               Not(Eq(A(obs, "session_id"),
                      A(message, "session_id"))))),
        [["set_attr", "obs", "status", "session_partition_blocked"],
         ["set_attr", "obs", "clause_a", ""],
         ["set_attr", "obs", "clause_b", ""],
         ["set_attr", "obs", "reply_minted", False],
         ["set_attr", "obs", "session_partition_mismatch", 1],
         ["set_attr", "obs", "partition_reason",
          "cross_session_prior_observation"],
         ["set_attr", "message", "session_partition_blocked", 1],
         ["set_attr", "message", "session_partition_reason",
          "cross_session_prior_observation"],
         ["del_edge", "obs", "derived_from_temporal_observation",
          "prior_obs"]],
        order=22,
    )
    r_part_prior = rule(
        "ci_v3_partition_cross_session_prior_turn_redact",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["message", "has_temporal_order_observation", "obs"],
         ["obs", "uses_prior_user_turn", "prior_msg"]],
        And(policy_on(),
            Eq(A(message, "session_stamped"), L(1)),
            Eq(A(obs, "session_stamped"), L(1)),
            Eq(A(prior_msg, "session_stamped"), L(1)),
            Or(Not(Eq(A(obs, "session_id"), A(prior_msg, "session_id"))),
               Not(Eq(A(message, "session_id"),
                      A(prior_msg, "session_id"))))),
        [["set_attr", "obs", "status", "session_partition_blocked"],
         ["set_attr", "obs", "clause_a", ""],
         ["set_attr", "obs", "clause_b", ""],
         ["set_attr", "obs", "reply_minted", False],
         ["set_attr", "obs", "session_partition_mismatch", 1],
         ["set_attr", "obs", "partition_reason",
          "cross_session_prior_user_turn"],
         ["set_attr", "message", "session_partition_blocked", 1],
         ["set_attr", "message", "session_partition_reason",
          "cross_session_prior_user_turn"],
         ["del_edge", "obs", "uses_prior_user_turn", "prior_msg"],
         ["del_edge", "message", "follows_turn", "prior_msg"]],
        order=22,
    )
    r_part_mismatch = rule(
        "ci_v3_partition_observation_message_mismatch",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["message", "has_temporal_order_observation", "obs"]],
        And(policy_on(),
            Eq(A(message, "session_stamped"), L(1)),
            Eq(A(obs, "session_stamped"), L(1)),
            Not(Eq(A(obs, "session_id"), A(message, "session_id")))),
        [["set_attr", "obs", "status", "session_partition_blocked"],
         ["set_attr", "obs", "clause_a", ""],
         ["set_attr", "obs", "clause_b", ""],
         ["set_attr", "obs", "reply_minted", False],
         ["set_attr", "obs", "session_partition_mismatch", 1],
         ["set_attr", "obs", "partition_reason",
          "observation_message_session_mismatch"],
         ["set_attr", "message", "session_partition_blocked", 1]],
        order=22,
    )
    r_part_follows = rule(
        "ci_v3_partition_cross_session_follows_turn",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["message", "follows_turn", "prior_msg"]],
        And(policy_on(),
            Eq(A(message, "session_stamped"), L(1)),
            Eq(A(prior_msg, "session_stamped"), L(1)),
            Not(Eq(A(message, "session_id"),
                   A(prior_msg, "session_id")))),
        [["set_attr", "message", "session_partition_cross_turn", 1],
         ["set_attr", "message",
          "session_partition_cross_turn_prior_session",
          term(A(prior_msg, "session_id"))],
         ["del_edge", "message", "follows_turn", "prior_msg"]],
        order=22,
    )
    same_session_msgs = Filter(
        NodesOfType("Message"), "m",
        And(Eq(A(V("m"), "from"), L("interlocutor")),
            Eq(A(V("m"), "session_stamped"), L(1)),
            Eq(A(V("m"), "session_id"), A(message, "session_id")),
            Lt(V("m"), message)))
    latest_same_session = Argmax(same_session_msgs, "m", V("m"))
    no_before_after = And(
        Eq(StrCount(msg_text, L(" before ")), L(0)),
        Eq(StrCount(msg_text, L(" after ")), L(0)),
        Eq(StrCount(msg_text, L(" Before ")), L(0)),
        Eq(StrCount(msg_text, L(" After ")), L(0)))
    no_pending_or_answered = Not(Exists(
        Neighbours(message, "has_temporal_order_observation"), "o",
        Or(Eq(A(V("o"), "status"), L("pending")),
           Eq(A(V("o"), "status"), L("answered")))))
    list_order = ITE(
        And(Gte(Idx(msg_text, L("earliest")), L(0)),
            Gte(Idx(msg_text, L("latest")), L(0))),
        L("earliest_to_latest"), L(""))
    r_restore = rule(
        "ci_v3_restore_same_session_followup",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["agent", "received", "message"],
         ["prior_msg", "has_temporal_order_observation", "prior_obs"]],
        And(policy_on(),
            Eq(A(message, "from"), L("interlocutor")),
            Eq(A(message, "session_stamped"), L(1)),
            Eq(A(message, "session_id"),
               A(agent, "active_persistent_conversation_id")),
            Not(Eq(A(message, "session_followup_restored"), L(1))),
            Eq(A(prior_msg, "from"), L("interlocutor")),
            Eq(A(prior_msg, "session_stamped"), L(1)),
            Eq(A(prior_msg, "session_id"), A(message, "session_id")),
            Eq(A(prior_obs, "session_stamped"), L(1)),
            Eq(A(prior_obs, "session_id"), A(message, "session_id")),
            Eq(A(prior_obs, "status"), L("answered")),
            Eq(A(prior_obs, "reply_minted"), L(True)),
            Gt(StrCount(A(prior_obs, "clause_a"), L("")), L(1)),
            Gt(StrCount(A(prior_obs, "clause_b"), L("")), L(1)),
            Eq(prior_msg, latest_same_session),
            no_before_after,
            _later_cue(msg_text),
            no_pending_or_answered),
        [["add_node", "new_obs", "TemporalOrderingObservation", {
            "status": "pending",
            "question": 2,
            "connective": term(A(prior_obs, "connective")),
            "clause_a": term(A(prior_obs, "clause_a")),
            "clause_b": term(A(prior_obs, "clause_b")),
            "requested_order": "later",
            "list_order": term(list_order),
            "source": "session_partition_same_session_followup",
            "session_id": term(A(message, "session_id")),
            "session_stamped": 1,
        }],
         ["add_edge", "message", "has_temporal_order_observation",
          "new_obs", {}],
         ["add_edge", "new_obs", "derived_from_temporal_observation",
          "prior_obs", {}],
         ["add_edge", "new_obs", "uses_prior_user_turn",
          "prior_msg", {}],
         ["set_attr", "message", "session_followup_restored", 1]],
        order=23,
    )
    r_stamp_reply = rule(
        "ci_v3_stamp_reply_session",
        [["agent", "has_causal_v3_session_policy", "spol"],
         ["reply", "responds_to", "message"]],
        And(policy_on(),
            Eq(TypeOf(V("reply")), L("Message")),
            Eq(A(V("reply"), "from"), L("agent")),
            Eq(A(message, "session_stamped"), L(1)),
            Not(Eq(A(V("reply"), "session_stamped"), L(1)))),
        [["set_attr", "reply", "session_id",
          term(A(message, "session_id"))],
         ["set_attr", "reply", "session_stamped", 1]],
        order=24,
    )
    return [r_stamp_q, r_stamp_s, r_stamp_latest, r_stamp_obs,
            r_part_derived, r_part_prior, r_part_mismatch, r_part_follows,
            r_restore, r_stamp_reply]


def _service_rules():
    spol = V("spol")
    ev = V("ev")
    gate = V("gate")
    repair = V("repair")
    event = V("event")
    rules = []
    rules.append(rule(
        "ci_v3_adopt_session_candidate",
        [["agent", "has_causal_v3_policy", "spol"],
         ["agent", "has_causal_v3_candidate_eval", "ev"],
         ["agent", "has_causal_v3_session_leak_gate", "gate"]],
        And(
            policy_on(),
            Eq(A(ev, "candidate_key"), L(SESSION_TEMPLATE)),
            Eq(A(ev, "eligible"), L(1.0)),
            Eq(A(ev, "ordinary_worker_verified"), L(1.0)),
            Eq(A(ev, "reload_proof"), L(1.0)),
            Eq(A(ev, "forbidden_effects"), L(0.0)),
            Eq(A(ev, "learned_mapping_preserved"), L(1.0)),
            Eq(A(ev, "full_graph_preserved"), L(1.0)),
            Eq(A(ev, "static_audit_ok"), L(1.0)),
            Eq(A(gate, "total_session_leaks"), L(0.0)),
            Eq(A(gate, "new_session_leaks"), L(0.0)),
            Eq(A(gate, "full_answer_verified"), L(1.0)),
            Not(Exists(
                NodesOfType(ADOPTED_TYPE), "a",
                Eq(A(V("a"), "repair_key"), L(REPAIR_KEY)))),
        ),
        [
            ["add_node", "repair", ADOPTED_TYPE, {
                "repair_key": REPAIR_KEY,
                "template_key": SESSION_TEMPLATE,
                "repair_bundle_keys": REPAIR_BUNDLE_KEYS,
                "status": "adopted",
                "candidate_built": 0.0,
                "learned_mapping_reused": 1.0,
                "learned_mapping_keys": "map:before,map:after",
                "engineered_rule_count": 24,
                "ordinary_worker_verified": 1.0,
                "provenance": "graph_validated_independent_adoption",
            }],
            ["add_edge", "agent", "has_causal_v3_adopted_candidate",
             "repair", {}],
        ],
        order=50,
        area="causal_v3_adoption",
    ))
    match_ctrl = [["agent", "has_causal_v3_policy", "spol"],
                  ["agent", "has_causal_v3_control_event", "event"],
                  ["agent", "has_causal_v3_adopted_candidate", "repair"]]
    rules.append(rule(
        "ci_v3_withdraw_session_candidate",
        match_ctrl,
        And(
            policy_on(),
            Eq(A(event, "action"), L("withdraw")),
            Eq(A(event, "repair_key"), A(repair, "repair_key")),
            Eq(A(repair, "status"), L("adopted")),
            Not(Eq(A(event, "applied"), L(1.0))),
        ),
        [
            ["set_attr", "repair", "status", "withdrawn"],
            ["set_attr", "repair", "control_reason",
             term(A(event, "reason"))],
            ["set_attr", "event", "applied", 1.0],
        ],
        order=60,
        area="causal_v3_control",
    ))
    rules.append(rule(
        "ci_v3_restore_session_candidate",
        match_ctrl,
        And(
            policy_on(),
            Eq(A(event, "action"), L("restore")),
            Eq(A(event, "repair_key"), A(repair, "repair_key")),
            Eq(A(repair, "status"), L("withdrawn")),
            Not(Eq(A(event, "applied"), L(1.0))),
        ),
        [
            ["set_attr", "repair", "status", "adopted"],
            ["set_attr", "repair", "control_reason",
             term(A(event, "reason"))],
            ["set_attr", "event", "applied", 1.0],
        ],
        order=61,
        area="causal_v3_control",
    ))
    return rules


def build():
    session_rules = _session_rules()
    guard_observation = _session_guard_observation()
    guard_prior = _session_guard_prior_turn()
    nodes = [
        {
            "local_id": 1,
            "type": POLICY_TYPE,
            "attrs": {
                "name": "autonomous_causal_investigator_v3",
                "version": "3.0.0",
                "enabled": 1.0,
                "observe": 1.0,
                "status": "adopted",
                "privacy": "hashes_counts_structural_only",
                "engineered_rules": 24,
                "learned_reuse": "existing_adopted_derived_answer_mapping",
                "session_gate": "zero_total_session_leaks",
            },
        },
        {
            "local_id": 2,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": SESSION_TEMPLATE,
                "kind": "graph_native_session_partition",
                "engineered": 1.0,
                "rule_bundle_json": json.dumps(
                    session_rules, sort_keys=True, separators=(",", ":")),
                "rule_names_json": json.dumps(
                    [r["name"] for r in session_rules]),
                "source": "seed:autonomous_causal_investigator_v3",
            },
        },
        {
            "local_id": 3,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": GUARD_TEMPLATE,
                "kind": "scoped_consumer_session_guard",
                "engineered": 1.0,
                "rule_names_json": json.dumps([
                    "ci_v3_scoped_observation_consumer_guards",
                    "ci_v3_scoped_prior_turn_consumer_guards",
                ]),
                "replace_observation_rule_names_json": json.dumps([
                    "asr_consumer_derived",
                    "apply_after_event_pair_followup",
                    "iu_apply_retained_after_ordering_construction",
                ]),
                "observation_consumer_guard_json": json.dumps(
                    guard_observation, sort_keys=True, separators=(",", ":")),
                "replace_prior_turn_rule_names_json": json.dumps([
                    "request_teacher_for_contextual_followup_reply_fix",
                ]),
                "prior_turn_consumer_guard_json": json.dumps(
                    guard_prior, sort_keys=True, separators=(",", ":")),
                "source": "seed:autonomous_causal_investigator_v3",
            },
        },
    ]
    edges = [
        {"src": {"role": "agent_root"}, "type": "has_causal_v3_policy",
         "tgt": {"local": 1}, "attrs": {}},
        {"src": {"role": "agent_root"},
         "type": "has_causal_v3_repair_template",
         "tgt": {"local": 2}, "attrs": {}},
        {"src": {"role": "agent_root"},
         "type": "has_causal_v3_repair_template",
         "tgt": {"local": 3}, "attrs": {}},
    ]
    edge_specs = [
        ("Agent", "has_causal_v3_policy", POLICY_TYPE),
        ("Agent", "has_causal_v3_repair_template", TEMPLATE_TYPE),
        ("Agent", "has_causal_v3_candidate_eval", CANDIDATE_EVAL_TYPE),
        ("Agent", "has_causal_v3_fresh_trial", FRESH_TRIAL_TYPE),
        ("Agent", "has_causal_v3_session_leak_gate", SESSION_GATE_TYPE),
        ("Agent", "has_causal_v3_adopted_candidate", ADOPTED_TYPE),
        ("Agent", "has_causal_v3_control_event", CONTROL_EVENT_TYPE),
        ("Agent", "has_causal_v3_run", RUN_TYPE),
    ]
    productions = []
    for index, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_causal_investigator_v3:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })
    return {
        "id": "autonomous_causal_investigator_v3",
        "version": "3.0.0",
        "depends_on": ["autonomous_causal_investigator_v2"],
        "area": "autonomous_causal_investigator_v3",
        "description": (
            "Additive v3 session partition for ordinary worker temporal "
            "responses: graph-native session stamping, cross-session "
            "redaction/unbinding, same-session followup restoration, and "
            "scoped session guards on existing temporal consumers; validated "
            "v2 parser+guard and learned DerivedAnswerMapping reused "
            "unchanged; zero total session leak gate."),
        "microtheory": {
            "name": "autonomous_causal_investigator_v3",
            "description": (
                "Temporal observations and replies belong to one session "
                "partition; a prior session's event clauses never bind, leak "
                "or answer in another session, while same-session followups "
                "remain answered from that session's latest answered "
                "observation."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": _service_rules(),
    }


def main() -> None:
    output = ROOT / "seeds/autonomous_causal_investigator_v3.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False, sort_keys=True)
        + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
