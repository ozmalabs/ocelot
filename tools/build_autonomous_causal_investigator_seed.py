#!/usr/bin/env python3
"""Emit seeds/autonomous_causal_investigator.json (graph data only).

No agent runs here and no live evidence, answers, expected labels, concern
keys or reply texts live in the seed.  The seed declares graph-native policy,
audit/hypothesis/intervention/retention/repair rules, Γ productions for every
edge type it uses, and two executable repair-rule templates as graph data:

* ``representation_bridge_v1`` — turns a mechanically projected neutral
  ``CausalParseCandidate`` into a pending ``TemporalOrderingObservation`` so
  the worker's existing independently derived answer mapping can consume it;
* ``surface_order_v1`` — the competing wrong proposal (surface clause order
  treated as earlier regardless of connective).

The Python world adapter only translates external I/O and runs disposable
forks; every classification, gate, attribution, retention, proposal,
validation-scoring, adoption and control decision lives in Rust rules here.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "CausalPolicy"
PRIOR_FINDING_TYPE = "CausalPriorFinding"
PRIOR_CASE_TYPE = "CausalPriorCase"
SOURCE_FACT_TYPE = "CausalSourceFact"
CASE_TYPE = "CausalCase"
STAGE_FACT_TYPE = "CausalStageFact"
HYPOTHESIS_TYPE = "CausalHypothesis"
INTERVENTION_TYPE = "CausalIntervention"
FINDING_TYPE = "CausalCauseFinding"
RETAINED_TYPE = "CausalRetainedCase"
PROPOSAL_TYPE = "CausalRepairProposal"
VALIDATION_RESULT_TYPE = "CausalValidationResult"
VALIDATION_SCORE_TYPE = "CausalValidationScore"
VALIDATION_RUN_TYPE = "CausalValidationRun"
ADOPTED_TYPE = "CausalAdoptedRepair"
CONTROL_EVENT_TYPE = "CausalControlEvent"
NEXT_ACTION_TYPE = "CausalNextAction"
TEMPLATE_TYPE = "CausalRepairTemplate"
RUN_TYPE = "CausalRun"

CAUSE_REPRESENTATION = "unavailable_representation"
CAUSE_CONSUMER = "missing_consumer"
CAUSE_CONTEXT = "lost_context"
CAUSE_ARBITRATION = "wrong_arbitration"
CAUSE_EVALUATOR = "evaluator_defect"

ALL_CAUSES = (
    CAUSE_REPRESENTATION, CAUSE_CONSUMER, CAUSE_CONTEXT,
    CAUSE_ARBITRATION, CAUSE_EVALUATOR,
)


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


def Exists(source, var_name, predicate):
    return {"type": "Exists", "source": source, "var_name": var_name,
            "predicate": predicate}


def NodesOfType(node_type):
    return {"type": "NodesOfType", "node_type": node_type}


def Count(source):
    return {"type": "Count", "source": source}


def Filter(source, var_name, predicate):
    return {"type": "Filter", "source": source, "var_name": var_name,
            "predicate": predicate}


def Neighbours(node, edge_type):
    return {"type": "Neighbours", "node": node, "edge_type": edge_type}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "observe"), L(1.0)))


def rule(name, match, where, effects, *, order=50, area="causal_investigation"):
    return {
        "name": name,
        "area": area,
        "order": order,
        "latency_class": "soft_realtime",
        "match": match,
        "where": where,
        "effects": effects,
        "batch": False,
    }


def _hyp_exists(case_var, cause):
    return Exists(
        NodesOfType(HYPOTHESIS_TYPE), "h",
        And(Eq(A(V("h"), "case_key"), A(V(case_var), "case_key")),
            Eq(A(V("h"), "cause_key"), L(cause))))


def _intervention_count(cause, field, value=1.0):
    return Count(Filter(
        NodesOfType(INTERVENTION_TYPE), "i",
        And(Eq(A(V("i"), "cause_key"), L(cause)),
            Eq(A(V("h"), "cause_key"), A(V("i"), "cause_key")),
            Eq(A(V("h"), "hypothesis_key"), A(V("i"), "hypothesis_key")),
            Eq(A(V("i"), field), L(value)))))


def _hyp_intervention_count(field, value):
    return Count(Filter(
        NodesOfType(INTERVENTION_TYPE), "i",
        And(Eq(A(V("h"), "hypothesis_key"), A(V("i"), "hypothesis_key")),
            Eq(A(V("i"), field), L(value)))))


def _hyp_trial_total():
    return Count(Filter(
        NodesOfType(INTERVENTION_TYPE), "i",
        Eq(A(V("h"), "hypothesis_key"), A(V("i"), "hypothesis_key"))))


def _supported_condition():
    return And(
        Gte(_hyp_intervention_count("rescue_flag", 1.0), L(2)),
        Gte(_hyp_intervention_count("reversal_flag", 1.0), L(2)),
        Gte(_hyp_intervention_count("positive_pass", 1.0), L(1)),
        Eq(_hyp_intervention_count("positive_fail", 1.0), L(0)),
        Gte(_hyp_intervention_count("sham_total", 1.0), L(1)),
        Eq(_hyp_intervention_count("sham_success", 1.0), L(0)),
        Gte(_hyp_intervention_count("wrong_total", 1.0), L(1)),
        Eq(_hyp_intervention_count("wrong_success", 1.0), L(0)),
        Gte(_hyp_intervention_count("negative_preserved", 1.0), L(1)),
        Eq(_hyp_intervention_count("negative_regressed", 1.0), L(0)),
        Gte(_hyp_intervention_count("isolation_pass", 1.0), L(1)),
        Eq(_hyp_intervention_count("isolation_leak", 1.0), L(0)),
        Gte(_hyp_intervention_count("retention_pass", 1.0), L(1)),
        Eq(_hyp_intervention_count("retention_fail", 1.0), L(0)),
    )


def _falsified_condition():
    return And(
        Gte(_hyp_trial_total(), L(1)),
        Or(
            Lt(_hyp_intervention_count("rescue_flag", 1.0), L(2)),
            Lt(_hyp_intervention_count("reversal_flag", 1.0), L(2)),
            Gte(_hyp_intervention_count("sham_success", 1.0), L(1)),
            Gte(_hyp_intervention_count("wrong_success", 1.0), L(1)),
            Gte(_hyp_intervention_count("negative_regressed", 1.0), L(1)),
            Gte(_hyp_intervention_count("isolation_leak", 1.0), L(1)),
            Gte(_hyp_intervention_count("retention_fail", 1.0), L(1)),
        ),
    )


def _template_rule_representation():
    return {
        "name": "ci_temporal_representation_bridge",
        "area": "autonomous_causal_investigator",
        "order": 5,
        "latency_class": "hard_realtime",
        "match": [
            ["agent", "received", "message"],
            ["message", "has_causal_parse_candidate", "cand"],
            ["agent", "has_causal_repair_policy", "pol"],
        ],
        "where": And(
            Eq(A(V("pol"), "status"), L("adopted")),
            Eq(A(V("cand"), "status"), L("parsed")),
            Eq(A(V("cand"), "kind"), L("temporal_pair")),
            Eq(A(V("cand"), "template_key"), L("representation_bridge_v1")),
            Not(Eq(A(V("cand"), "connective"), L(""))),
            Not(Eq(A(V("cand"), "clause_a"), L(""))),
            Not(Eq(A(V("cand"), "clause_b"), L(""))),
            Not(Eq(A(V("cand"), "requested_order"), L(""))),
            Eq(Count(Neighbours(V("message"),
                                "has_temporal_order_observation")), L(0)),
        ),
        "effects": [
            ["add_node", "obs", "TemporalOrderingObservation", {
                "status": "pending",
                "question": 1,
                "connective": term(A(V("cand"), "connective")),
                "clause_a": term(A(V("cand"), "clause_a")),
                "clause_b": term(A(V("cand"), "clause_b")),
                "requested_order": term(A(V("cand"), "requested_order")),
                "list_order": term(A(V("cand"), "list_order")),
                "source": "causal_representation_bridge_v1",
            }],
            ["add_edge", "message", "has_temporal_order_observation",
             "obs", {}],
        ],
        "batch": False,
    }


def _template_rule_surface():
    return {
        "name": "ci_temporal_surface_order_bridge",
        "area": "autonomous_causal_investigator",
        "order": 5,
        "latency_class": "hard_realtime",
        "match": [
            ["agent", "received", "message"],
            ["message", "has_causal_parse_candidate", "cand"],
            ["agent", "has_causal_repair_policy", "pol"],
        ],
        "where": And(
            Eq(A(V("pol"), "status"), L("adopted")),
            Eq(A(V("cand"), "status"), L("parsed")),
            Eq(A(V("cand"), "kind"), L("temporal_pair")),
            Eq(A(V("cand"), "template_key"), L("surface_order_v1")),
            Not(Eq(A(V("cand"), "clause_a"), L(""))),
            Not(Eq(A(V("cand"), "clause_b"), L(""))),
            Not(Eq(A(V("cand"), "requested_order"), L(""))),
            Eq(Count(Neighbours(V("message"),
                                "has_temporal_order_observation")), L(0)),
        ),
        "effects": [
            ["add_node", "obs", "TemporalOrderingObservation", {
                "status": "pending",
                "question": 1,
                "connective": "before",
                "clause_a": term(A(V("cand"), "clause_a")),
                "clause_b": term(A(V("cand"), "clause_b")),
                "requested_order": term(A(V("cand"), "requested_order")),
                "list_order": term(A(V("cand"), "list_order")),
                "source": "causal_surface_order_bridge_v1",
            }],
            ["add_edge", "message", "has_temporal_order_observation",
             "obs", {}],
        ],
        "batch": False,
    }


def _template_rule_arbitration_guard():
    return {
        "name": "ci_temporal_observation_arbitration_guard",
        "area": "autonomous_causal_investigator",
        "order": 8,
        "latency_class": "hard_realtime",
        "match": [
            ["agent", "has_causal_repair_policy", "pol"],
            ["agent", "received", "message"],
            ["message", "has_temporal_order_observation", "obs"],
            ["message", "has_conversation_task_plan", "plan"],
        ],
        "where": And(
            Eq(A(V("pol"), "status"), L("adopted")),
            Or(
                Eq(A(V("obs"), "status"), L("answered")),
                Eq(A(V("obs"), "reply_minted"), L(True)),
            ),
            Not(Eq(A(V("plan"), "status"),
                   L("superseded_by_temporal_observation"))),
        ),
        "effects": [
            ["set_attr", "plan", "reply", ""],
            ["set_attr", "plan", "status",
             "superseded_by_temporal_observation"],
        ],
        "batch": False,
    }


def _template_rule_source_abstention():
    return {
        "name": "ci_source_evidence_abstention_consumer",
        "area": "autonomous_causal_investigator",
        "order": 6,
        "latency_class": "hard_realtime",
        "match": [
            ["agent", "received", "message"],
            ["message", "has_causal_parse_candidate", "cand"],
            ["agent", "has_causal_repair_policy", "pol"],
        ],
        "where": And(
            Eq(A(V("pol"), "status"), L("adopted")),
            Eq(A(V("cand"), "status"), L("parsed")),
            Eq(A(V("cand"), "kind"), L("source_request")),
            Eq(A(V("cand"), "template_key"), L("source_abstention_v1")),
            Not(Eq(A(V("cand"), "probe_consumed"), L(1.0))),
        ),
        "effects": [
            ["add_node", "reply", "Message", {
                "from": "agent",
                "kind": "abstention",
                "basis": "source_evidence_missing",
                "causal_probe_reply": 1.0,
                "text": "I don't have the source evidence packet attached for "
                        "that request. Please attach the relevant file or "
                        "excerpt so I can trace it from evidence.",
            }],
            ["add_edge", "reply", "responds_to", "message", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["set_attr", "cand", "probe_consumed", 1.0],
        ],
        "batch": False,
    }


def build():
    rules = []
    # 1. Prior finding audit: controls are part of ground truth.  A confirmed
    # gap verdict whose matched controls did not all pass is an evaluator defect.
    match_prior = [
        ["agent", "has_causal_policy", "pol"],
        ["agent", "has_causal_prior_finding", "finding"],
    ]
    rules.append(rule(
        "ci_audit_prior_control_failed",
        match_prior,
        And(
            policy_on(),
            Eq(A(V("finding"), "audit_status"), L("pending")),
            Or(
                Eq(A(V("finding"), "controls_present"), L(0.0)),
                Eq(A(V("finding"), "control_total"), L(0.0)),
                Lt(A(V("finding"), "control_passes"),
                   A(V("finding"), "control_total")),
                Lt(A(V("finding"), "positive_passes"),
                   A(V("finding"), "positive_total")),
            ),
            Eq(A(V("finding"), "verdict"), L("confirmed_gap")),
        ),
        [
            ["set_attr", "finding", "audit_status",
             "evaluator_defect_control_gate_incomplete"],
            ["set_attr", "finding", "trusted", 0.0],
            ["set_attr", "finding", "corrected_verdict", "deferred_unknown"],
            ["set_attr", "finding", "corrected_reason",
             "matched_controls_not_all_passed"],
        ],
        order=10,
        area="causal_audit",
    ))
    rules.append(rule(
        "ci_audit_prior_clean",
        match_prior,
        And(
            policy_on(),
            Eq(A(V("finding"), "audit_status"), L("pending")),
            Gte(A(V("finding"), "controls_present"), L(1.0)),
            Gt(A(V("finding"), "control_total"), L(0.0)),
            Gte(A(V("finding"), "control_passes"),
                A(V("finding"), "control_total")),
            Gte(A(V("finding"), "positive_total"), L(1.0)),
        ),
        [
            ["set_attr", "finding", "audit_status",
             "control_gate_passed"],
            ["set_attr", "finding", "trusted", 1.0],
            ["set_attr", "finding", "corrected_verdict",
             term(A(V("finding"), "verdict"))],
            ["set_attr", "finding", "corrected_reason", "controls_passed"],
        ],
        order=11,
        area="causal_audit",
    ))

    # 2. Hypothesis generation: each cause is a distinct structural hypothesis
    # for a case; competing hypotheses coexist so intervention can select.
    match_case = [
        ["agent", "has_causal_policy", "pol"],
        ["agent", "has_causal_case", "case"],
    ]
    hyp_specs = [
        (CAUSE_REPRESENTATION, "ci_hypothesis_unavailable_representation",
         And(Eq(A(V("case"), "shape_temporal_pair"), L(1.0)),
             Eq(A(V("case"), "observation_count"), L(0.0)))),
        (CAUSE_CONSUMER, "ci_hypothesis_missing_consumer",
         And(Eq(A(V("case"), "shape_source_request"), L(1.0)),
             Eq(A(V("case"), "source_consumer_count"), L(0.0)))),
        (CAUSE_CONTEXT, "ci_hypothesis_lost_context",
         And(Eq(A(V("case"), "shape_context_followup"), L(1.0)),
             Eq(A(V("case"), "prior_context_count"), L(0.0)))),
        (CAUSE_ARBITRATION, "ci_hypothesis_wrong_arbitration",
         And(Eq(A(V("case"), "shape_temporal_pair"), L(1.0)),
             Eq(A(V("case"), "competing_plan_present"), L(1.0)))),
        (CAUSE_EVALUATOR, "ci_hypothesis_evaluator_defect", L(True)),
    ]
    for cause, name, extra in hyp_specs:
        rules.append(rule(
            name,
            match_case,
            And(
                policy_on(),
                extra,
                Not(_hyp_exists("case", cause)),
            ),
            [
                ["add_node", "hyp", HYPOTHESIS_TYPE, {
                    "hypothesis_key": term(StringConcat([
                        L("hyp:"), A(V("case"), "case_key"), L(":" + cause)])),
                    "case_key": term(A(V("case"), "case_key")),
                    "cause_key": cause,
                    "status": "pending",
                    "initial_signal": 1.0,
                    "provenance": "graph_competing_structural_hypothesis",
                }],
                ["add_edge", "agent", "has_causal_hypothesis", "hyp", {}],
                ["add_edge", "hyp", "about_case", "case", {}],
            ],
            order=20,
            area="causal_hypothesis",
        ))

    # 3. Judge hypotheses from controlled interventions with strict gates:
    # independent fresh rescue AND reversal, plus all controls.
    match_hyp = [
        ["agent", "has_causal_policy", "pol"],
        ["agent", "has_causal_hypothesis", "h"],
    ]
    rules.append(rule(
        "ci_hypothesis_supported_by_interventions",
        match_hyp,
        And(
            policy_on(),
            Eq(A(V("h"), "status"), L("pending")),
            _supported_condition(),
        ),
        [
            ["set_attr", "h", "status", "supported"],
            ["set_attr", "h", "provenance",
             "graph_supported_by_fresh_rescue_and_reversal"],
        ],
        order=30,
        area="causal_judgment",
    ))
    rules.append(rule(
        "ci_hypothesis_falsified_by_interventions",
        match_hyp,
        And(
            policy_on(),
            Eq(A(V("h"), "status"), L("pending")),
            _falsified_condition(),
        ),
        [
            ["set_attr", "h", "status", "unsupported"],
            ["set_attr", "h", "provenance",
             "graph_falsified_by_controlled_intervention"],
        ],
        order=31,
        area="causal_judgment",
    ))

    # 4. Attributed cause finding only for supported hypotheses.
    rules.append(rule(
        "ci_create_attributed_cause_finding",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_hypothesis", "h"],
            ["h", "about_case", "case"],
        ],
        And(
            policy_on(),
            Eq(A(V("h"), "status"), L("supported")),
            Not(Exists(NodesOfType(FINDING_TYPE), "f",
                       Eq(A(V("f"), "hypothesis_key"),
                          A(V("h"), "hypothesis_key")))),
        ),
        [
            ["add_node", "finding", FINDING_TYPE, {
                "finding_key": term(StringConcat([
                    L("cause:"), A(V("h"), "hypothesis_key")])),
                "hypothesis_key": term(A(V("h"), "hypothesis_key")),
                "case_key": term(A(V("case"), "case_key")),
                "cause_key": term(A(V("h"), "cause_key")),
                "evidence_sha": term(A(V("case"), "evidence_sha")),
                "status": "attributed",
                "repair_eligible": 0.0,
                "repair_template": "",
                "provenance": "graph_causal_intervention_attribution",
            }],
            ["add_edge", "agent", "has_causal_cause_finding", "finding", {}],
            ["add_edge", "finding", "from_hypothesis", "h", {}],
            ["add_edge", "finding", "about_case", "case", {}],
            ["set_attr", "h", "status", "attributed"],
        ],
        order=40,
        area="causal_attribution",
    ))
    rules.append(rule(
        "ci_mark_repairable_representation_finding",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_cause_finding", "finding"],
            ["finding", "about_case", "case"],
        ],
        And(
            policy_on(),
            Eq(A(V("finding"), "cause_key"), L(CAUSE_REPRESENTATION)),
            Eq(A(V("case"), "shape_temporal_pair"), L(1.0)),
            Eq(A(V("case"), "consumer_present"), L(1.0)),
            Eq(A(V("finding"), "repair_eligible"), L(0.0)),
        ),
        [
            ["set_attr", "finding", "repair_eligible", 1.0],
            ["set_attr", "finding", "repair_template",
             "representation_bridge_v1"],
        ],
        order=41,
        area="causal_attribution",
    ))

    # 5. Retain every case with explicit unresolved status and next
    # discriminator; reopen only on a new evidence digest.
    rules.append(rule(
        "ci_retain_case",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_case", "case"],
        ],
        And(
            policy_on(),
            Not(Exists(NodesOfType(RETAINED_TYPE), "r",
                       Eq(A(V("r"), "case_key"),
                          A(V("case"), "case_key")))),
        ),
        [
            ["add_node", "retained", RETAINED_TYPE, {
                "retained_key": term(StringConcat([
                    L("retain:"), A(V("case"), "case_key")])),
                "case_key": term(A(V("case"), "case_key")),
                "evidence_digest": term(A(V("case"), "evidence_digest")),
                "evidence_sha": term(A(V("case"), "evidence_sha")),
                "status": "unresolved_retained",
                "next_discriminator": "collect_fresh_failure_trace",
                "reopen_policy": "new_evidence_digest_only",
                "provenance": "graph_retained_unresolved_case",
            }],
            ["add_edge", "agent", "has_causal_retained_case", "retained", {}],
            ["add_edge", "retained", "about_case", "case", {}],
        ],
        order=45,
        area="causal_retention",
    ))
    discrim_rules = [
        ("ci_retained_next_context", "shape_context_followup",
         "supply_prior_turn_and_answered_event_pair"),
        ("ci_retained_next_source", "shape_source_request",
         "attach_evaluated_source_evidence_or_approve_source_reader"),
        ("ci_retained_next_temporal", "shape_temporal_pair",
         "validate_representation_bridge_candidate"),
    ]
    for name, flag, text in discrim_rules:
        rules.append(rule(
            name,
            [
                ["agent", "has_causal_policy", "pol"],
                ["agent", "has_causal_retained_case", "retained"],
                ["retained", "about_case", "case"],
            ],
            And(
                policy_on(),
                Eq(A(V("case"), flag), L(1.0)),
                Eq(A(V("retained"), "next_discriminator"),
                   L("collect_fresh_failure_trace")),
            ),
            [
                ["set_attr", "retained", "next_discriminator", text],
            ],
            order=46,
            area="causal_retention",
        ))

    # 6. Admissible repair proposal derived from supported findings; a
    # competing wrong proposal is always generated alongside for rejection.
    rules.append(rule(
        "ci_propose_representation_bridge",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_cause_finding", "finding"],
        ],
        And(
            policy_on(),
            Eq(A(V("finding"), "cause_key"), L(CAUSE_REPRESENTATION)),
            Eq(A(V("finding"), "repair_eligible"), L(1.0)),
            Not(Exists(NodesOfType(FINDING_TYPE), "other",
                       And(Eq(A(V("other"), "cause_key"),
                              L(CAUSE_REPRESENTATION)),
                           Eq(A(V("other"), "repair_eligible"), L(1.0)),
                           Lt(A(V("other"), "finding_key"),
                              A(V("finding"), "finding_key"))))),
            Not(Exists(NodesOfType(PROPOSAL_TYPE), "p",
                       And(Eq(A(V("p"), "template_key"),
                              L("representation_bridge_v1")),
                           Eq(A(V("p"), "kind"), L("derived"))))),
        ),
        [
            ["add_node", "proposal", PROPOSAL_TYPE, {
                "proposal_key": "prop:representation_bridge_v1",
                "template_key": "representation_bridge_v1",
                "kind": "derived",
                "status": "eligible",
                "finding_key": term(A(V("finding"), "finding_key")),
                "case_key": term(A(V("finding"), "case_key")),
                "evidence_sha": term(A(V("finding"), "evidence_sha")),
                "provenance": "graph_derived_from_supported_cause",
            }],
            ["add_edge", "agent", "has_causal_repair_proposal",
             "proposal", {}],
            ["add_edge", "proposal", "proposed_from", "finding", {}],
        ],
        order=50,
        area="causal_repair",
    ))
    rules.append(rule(
        "ci_propose_competing_surface_order",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_cause_finding", "finding"],
        ],
        And(
            policy_on(),
            Eq(A(V("finding"), "cause_key"), L(CAUSE_REPRESENTATION)),
            Eq(A(V("finding"), "repair_eligible"), L(1.0)),
            Not(Exists(NodesOfType(FINDING_TYPE), "other",
                       And(Eq(A(V("other"), "cause_key"),
                              L(CAUSE_REPRESENTATION)),
                           Eq(A(V("other"), "repair_eligible"), L(1.0)),
                           Lt(A(V("other"), "finding_key"),
                              A(V("finding"), "finding_key"))))),
            Not(Exists(NodesOfType(PROPOSAL_TYPE), "p",
                       Eq(A(V("p"), "template_key"), L("surface_order_v1")))),
        ),
        [
            ["add_node", "proposal", PROPOSAL_TYPE, {
                "proposal_key": "prop:surface_order_v1",
                "template_key": "surface_order_v1",
                "kind": "competing",
                "status": "competing",
                "finding_key": term(A(V("finding"), "finding_key")),
                "case_key": term(A(V("finding"), "case_key")),
                "evidence_sha": term(A(V("finding"), "evidence_sha")),
                "provenance": "graph_competing_wrong_proposal",
            }],
            ["add_edge", "agent", "has_causal_repair_proposal",
             "proposal", {}],
            ["add_edge", "proposal", "proposed_from", "finding", {}],
        ],
        order=51,
        area="causal_repair",
    ))

    # 7. Score validation results by observed oracle comparison only.
    match_result = [
        ["agent", "has_causal_policy", "pol"],
        ["agent", "has_causal_validation_result", "res"],
    ]
    rules.append(rule(
        "ci_score_validation_positive_pass",
        match_result,
        And(
            policy_on(),
            Eq(A(V("res"), "case_family"), L("positive")),
            Eq(A(V("res"), "positive_pass"), L(1.0)),
            Not(Eq(A(V("res"), "scored"), L(1.0))),
        ),
        [
            ["add_node", "score", VALIDATION_SCORE_TYPE, {
                "score_key": term(StringConcat([
                    L("score:"), A(V("res"), "result_key")])),
                "arm": term(A(V("res"), "arm")),
                "case_key": term(A(V("res"), "case_key")),
                "case_family": "positive",
                "passed": 1.0,
                "provenance": "graph_validation_positive_oracle",
            }],
            ["add_edge", "agent", "has_causal_validation_score", "score", {}],
            ["set_attr", "res", "scored", 1.0],
        ],
        order=60,
        area="causal_validation",
    ))
    rules.append(rule(
        "ci_score_validation_positive_fail",
        match_result,
        And(
            policy_on(),
            Eq(A(V("res"), "case_family"), L("positive")),
            Eq(A(V("res"), "positive_pass"), L(0.0)),
            Not(Eq(A(V("res"), "scored"), L(1.0))),
        ),
        [
            ["add_node", "score", VALIDATION_SCORE_TYPE, {
                "score_key": term(StringConcat([
                    L("score:"), A(V("res"), "result_key")])),
                "arm": term(A(V("res"), "arm")),
                "case_key": term(A(V("res"), "case_key")),
                "case_family": "positive",
                "passed": 0.0,
                "provenance": "graph_validation_positive_oracle",
            }],
            ["add_edge", "agent", "has_causal_validation_score", "score", {}],
            ["set_attr", "res", "scored", 1.0],
        ],
        order=61,
        area="causal_validation",
    ))
    rules.append(rule(
        "ci_score_validation_preserved",
        match_result,
        And(
            policy_on(),
            Not(Eq(A(V("res"), "case_family"), L("positive"))),
            Eq(A(V("res"), "preserved"), L(1.0)),
            Not(Eq(A(V("res"), "scored"), L(1.0))),
        ),
        [
            ["add_node", "score", VALIDATION_SCORE_TYPE, {
                "score_key": term(StringConcat([
                    L("score:"), A(V("res"), "result_key")])),
                "arm": term(A(V("res"), "arm")),
                "case_key": term(A(V("res"), "case_key")),
                "case_family": term(A(V("res"), "case_family")),
                "passed": 1.0,
                "provenance": "graph_validation_preservation",
            }],
            ["add_edge", "agent", "has_causal_validation_score", "score", {}],
            ["set_attr", "res", "scored", 1.0],
        ],
        order=62,
        area="causal_validation",
    ))
    rules.append(rule(
        "ci_score_validation_regression",
        match_result,
        And(
            policy_on(),
            Not(Eq(A(V("res"), "case_family"), L("positive"))),
            Eq(A(V("res"), "preserved"), L(0.0)),
            Not(Eq(A(V("res"), "scored"), L(1.0))),
        ),
        [
            ["add_node", "score", VALIDATION_SCORE_TYPE, {
                "score_key": term(StringConcat([
                    L("score:"), A(V("res"), "result_key")])),
                "arm": term(A(V("res"), "arm")),
                "case_key": term(A(V("res"), "case_key")),
                "case_family": term(A(V("res"), "case_family")),
                "passed": 0.0,
                "provenance": "graph_validation_preservation",
            }],
            ["add_edge", "agent", "has_causal_validation_score", "score", {}],
            ["set_attr", "res", "scored", 1.0],
        ],
        order=63,
        area="causal_validation",
    ))

    def count_results(arm, family=None, passed=None):
        conds = [Eq(A(V("r"), "arm"), L(arm))]
        if family is not None:
            conds.append(Eq(A(V("r"), "case_family"), L(family)))
        if passed is not None:
            conds.append(Eq(A(V("r"), "passed"), L(passed)))
        return Count(Filter(NodesOfType(VALIDATION_SCORE_TYPE), "r",
                            And(*conds)))

    match_proposal = [
        ["agent", "has_causal_policy", "pol"],
        ["agent", "has_causal_repair_proposal", "prop"],
        ["agent", "has_causal_validation_run", "run"],
    ]
    # Adoption: strict positive gain over parent, all positives pass,
    # all controls/negatives preserved, no forbidden effects, competing worse,
    # reload proof verified.
    rules.append(rule(
        "ci_adopt_derived_repair",
        match_proposal,
        And(
            policy_on(),
            Eq(A(V("prop"), "status"), L("eligible")),
            Eq(A(V("prop"), "kind"), L("derived")),
            Eq(A(V("prop"), "template_key"), L("representation_bridge_v1")),
            Eq(A(V("run"), "arm"), L("candidate")),
            Eq(A(V("run"), "complete"), L(1.0)),
            Eq(A(V("run"), "reload_proof"), L(1.0)),
            Eq(A(V("run"), "forbidden_effects"), L(0.0)),
            Gt(count_results("candidate", "positive", 1.0), L(0)),
            Eq(count_results("candidate", "positive", 0.0), L(0)),
            Gt(count_results("candidate", "positive", 1.0),
               count_results("parent", "positive", 1.0)),
            Eq(count_results("candidate", "negative", 0.0), L(0)),
            Eq(count_results("candidate", "control", 0.0), L(0)),
            Gt(count_results("candidate", "negative", 1.0), L(0)),
            Gt(count_results("candidate", "control", 1.0), L(0)),
            Gt(count_results("candidate", "positive", 1.0),
               count_results("competing", "positive", 1.0)),
            Not(Exists(NodesOfType(ADOPTED_TYPE), "a",
                       Eq(A(V("a"), "template_key"),
                          L("representation_bridge_v1")))),
        ),
        [
            ["add_node", "repair", ADOPTED_TYPE, {
                "repair_key": "repair:representation_bridge_v1",
                "template_key": "representation_bridge_v1",
                "proposal_key": term(A(V("prop"), "proposal_key")),
                "status": "adopted",
                "provenance": "graph_validated_independent_adoption",
            }],
            ["add_edge", "agent", "has_causal_adopted_repair",
             "repair", {}],
            ["add_edge", "repair", "adopted_from", "prop", {}],
            ["set_attr", "prop", "status", "adopted"],
            ["set_attr", "repair", "candidate_positive",
             term(count_results("candidate", "positive", 1.0))],
            ["set_attr", "repair", "parent_positive",
             term(count_results("parent", "positive", 1.0))],
            ["set_attr", "repair", "competing_positive",
             term(count_results("competing", "positive", 1.0))],
        ],
        order=70,
        area="causal_adoption",
    ))
    rules.append(rule(
        "ci_reject_competing_proposal",
        match_proposal,
        And(
            policy_on(),
            Eq(A(V("prop"), "status"), L("competing")),
            Eq(A(V("prop"), "template_key"), L("surface_order_v1")),
            Eq(A(V("run"), "arm"), L("competing")),
            Eq(A(V("run"), "complete"), L(1.0)),
            Or(
                Gt(count_results("competing", "positive", 0.0), L(0)),
                Gt(count_results("competing", "negative", 0.0), L(0)),
                Gt(count_results("competing", "control", 0.0), L(0)),
            ),
        ),
        [
            ["set_attr", "prop", "status", "rejected"],
            ["set_attr", "prop", "rejection_reason",
             "competing_requires_control_or_positive_failures"],
        ],
        order=71,
        area="causal_adoption",
    ))
    rules.append(rule(
        "ci_reject_no_gain_proposal",
        match_proposal,
        And(
            policy_on(),
            Eq(A(V("prop"), "status"), L("eligible")),
            Eq(A(V("run"), "arm"), L("candidate")),
            Eq(A(V("run"), "complete"), L(1.0)),
            Or(
                Gt(count_results("candidate", "positive", 0.0), L(0)),
                Gt(count_results("candidate", "negative", 0.0), L(0)),
                Gt(count_results("candidate", "control", 0.0), L(0)),
                Not(Gt(count_results("candidate", "positive", 1.0),
                       count_results("parent", "positive", 1.0))),
                Not(Eq(A(V("run"), "reload_proof"), L(1.0))),
            ),
            Not(Exists(NodesOfType(ADOPTED_TYPE), "a",
                       Eq(A(V("a"), "template_key"),
                          L("representation_bridge_v1")))),
        ),
        [
            ["set_attr", "prop", "status", "rejected"],
            ["set_attr", "prop", "rejection_reason",
             "no_gain_regression_or_reload_failure"],
        ],
        order=72,
        area="causal_adoption",
    ))

    # 8. Selective operator withdrawal / restoration of adopted repair.
    rules.append(rule(
        "ci_withdraw_adopted_repair",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_control_event", "event"],
            ["agent", "has_causal_adopted_repair", "repair"],
        ],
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
        order=80,
        area="causal_control",
    ))
    rules.append(rule(
        "ci_restore_adopted_repair",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_control_event", "event"],
            ["agent", "has_causal_adopted_repair", "repair"],
        ],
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
        order=81,
        area="causal_control",
    ))

    # 9. Retained results drive the next cycle: update after adoption and
    # materialize explicit next-action nodes; no auto-promotion.
    rules.append(rule(
        "ci_retained_after_candidate_persisted",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_retained_case", "retained"],
            ["retained", "about_case", "case"],
            ["agent", "has_causal_adopted_repair", "repair"],
        ],
        And(
            policy_on(),
            Eq(A(V("repair"), "status"), L("adopted")),
            Eq(A(V("case"), "shape_temporal_pair"), L(1.0)),
        ),
        [
            ["set_attr", "retained", "status",
             "candidate_persisted_review_required"],
            ["set_attr", "retained", "next_discriminator",
             "operator_review_sealed_probes_and_deploy_decision"],
        ],
        order=85,
        area="causal_retention",
    ))
    rules.append(rule(
        "ci_next_action_for_retained",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_retained_case", "retained"],
        ],
        And(
            policy_on(),
            Not(Exists(NodesOfType(NEXT_ACTION_TYPE), "n",
                       Eq(A(V("n"), "retained_key"),
                          A(V("retained"), "retained_key")))),
        ),
        [
            ["add_node", "action_node", NEXT_ACTION_TYPE, {
                "action_key": term(StringConcat([
                    L("next:"), A(V("retained"), "retained_key")])),
                "retained_key": term(A(V("retained"), "retained_key")),
                "case_key": term(A(V("retained"), "case_key")),
                "action": term(A(V("retained"), "next_discriminator")),
                "status": "pending_next_cycle",
                "provenance": "graph_retained_result_next_cycle",
            }],
            ["add_edge", "agent", "has_causal_next_action",
             "action_node", {}],
        ],
        order=86,
        area="causal_retention",
    ))
    rules.append(rule(
        "ci_next_action_refresh_after_adoption",
        [
            ["agent", "has_causal_policy", "pol"],
            ["agent", "has_causal_retained_case", "retained"],
            ["agent", "has_causal_next_action", "action_node"],
        ],
        And(
            policy_on(),
            Eq(A(V("action_node"), "retained_key"),
               A(V("retained"), "retained_key")),
            Not(Eq(A(V("action_node"), "action"),
                   A(V("retained"), "next_discriminator"))),
        ),
        [
            ["set_attr", "action_node", "action",
             term(A(V("retained"), "next_discriminator"))],
        ],
        order=87,
        area="causal_retention",
    ))

    # Seed nodes: policy + repair templates as graph data.
    nodes = [{
        "local_id": 1,
        "type": POLICY_TYPE,
        "attrs": {
            "name": "autonomous_causal_investigator_v1",
            "version": "1.0.0",
            "enabled": 1.0,
            "observe": 1.0,
            "privacy": "hashes_counts_structural_only",
        },
    }, {
        "local_id": 2,
        "type": TEMPLATE_TYPE,
        "attrs": {
            "template_key": "representation_bridge_v1",
            "kind": "derived",
            "rule_name": "ci_temporal_representation_bridge",
            "rule_json": json.dumps(
                _template_rule_representation(), sort_keys=True,
                separators=(",", ":")),
            "guard_template_key": "temporal_arbitration_guard_v1",
            "source": "seed:autonomous_causal_investigator",
        },
    }, {
        "local_id": 3,
        "type": TEMPLATE_TYPE,
        "attrs": {
            "template_key": "surface_order_v1",
            "kind": "competing",
            "rule_name": "ci_temporal_surface_order_bridge",
            "rule_json": json.dumps(
                _template_rule_surface(), sort_keys=True,
                separators=(",", ":")),
            "guard_template_key": "temporal_arbitration_guard_v1",
            "source": "seed:autonomous_causal_investigator",
        },
    }, {
        "local_id": 4,
        "type": TEMPLATE_TYPE,
        "attrs": {
            "template_key": "source_abstention_v1",
            "kind": "probe_only",
            "rule_name": "ci_source_evidence_abstention_consumer",
            "rule_json": json.dumps(
                _template_rule_source_abstention(), sort_keys=True,
                separators=(",", ":")),
            "source": "seed:autonomous_causal_investigator",
        },
    }, {
        "local_id": 5,
        "type": TEMPLATE_TYPE,
        "attrs": {
            "template_key": "temporal_arbitration_guard_v1",
            "kind": "guard",
            "rule_name": "ci_temporal_observation_arbitration_guard",
            "rule_json": json.dumps(
                _template_rule_arbitration_guard(), sort_keys=True,
                separators=(",", ":")),
            "source": "seed:autonomous_causal_investigator",
        },
    }]
    edges = [
        {"src": {"role": "agent_root"}, "type": "has_causal_policy",
         "tgt": {"local": 1}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_repair_template",
         "tgt": {"local": 2}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_repair_template",
         "tgt": {"local": 3}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_repair_template",
         "tgt": {"local": 4}, "attrs": {}},
        {"src": {"role": "agent_root"}, "type": "has_causal_repair_template",
         "tgt": {"local": 5}, "attrs": {}},
    ]

    edge_specs = [
        ("Agent", "has_causal_policy", POLICY_TYPE),
        ("Agent", "has_causal_prior_finding", PRIOR_FINDING_TYPE),
        ("Agent", "has_causal_prior_case", PRIOR_CASE_TYPE),
        ("Agent", "has_causal_source_fact", SOURCE_FACT_TYPE),
        ("Agent", "has_causal_case", CASE_TYPE),
        ("Agent", "has_causal_stage_fact", STAGE_FACT_TYPE),
        ("Agent", "has_causal_hypothesis", HYPOTHESIS_TYPE),
        ("Agent", "has_causal_intervention", INTERVENTION_TYPE),
        ("Agent", "has_causal_cause_finding", FINDING_TYPE),
        ("Agent", "has_causal_retained_case", RETAINED_TYPE),
        ("Agent", "has_causal_repair_proposal", PROPOSAL_TYPE),
        ("Agent", "has_causal_validation_result", VALIDATION_RESULT_TYPE),
        ("Agent", "has_causal_validation_score", VALIDATION_SCORE_TYPE),
        ("Agent", "has_causal_validation_run", VALIDATION_RUN_TYPE),
        ("Agent", "has_causal_adopted_repair", ADOPTED_TYPE),
        ("Agent", "has_causal_control_event", CONTROL_EVENT_TYPE),
        ("Agent", "has_causal_next_action", NEXT_ACTION_TYPE),
        ("Agent", "has_causal_repair_template", TEMPLATE_TYPE),
        ("Agent", "has_causal_run", RUN_TYPE),
        ("CausalPriorCase", "belongs_to_finding", PRIOR_FINDING_TYPE),
        ("CausalCase", "has_stage_fact", STAGE_FACT_TYPE),
        ("CausalCase", "from_prior_finding", PRIOR_FINDING_TYPE),
        ("CausalHypothesis", "about_case", CASE_TYPE),
        ("CausalIntervention", "tests_hypothesis", HYPOTHESIS_TYPE),
        ("CausalIntervention", "about_case", CASE_TYPE),
        ("CausalCauseFinding", "from_hypothesis", HYPOTHESIS_TYPE),
        ("CausalCauseFinding", "about_case", CASE_TYPE),
        ("CausalRetainedCase", "about_case", CASE_TYPE),
        ("CausalRepairProposal", "proposed_from", FINDING_TYPE),
        ("CausalValidationResult", "for_proposal", PROPOSAL_TYPE),
        ("CausalValidationScore", "scores_result", VALIDATION_RESULT_TYPE),
        ("CausalAdoptedRepair", "adopted_from", PROPOSAL_TYPE),
        ("CausalNextAction", "for_retained", RETAINED_TYPE),
    ]
    productions = []
    for index, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_causal_investigator:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "autonomous_causal_investigator",
        "version": "1.0.0",
        "depends_on": [],
        "area": "autonomous_causal_investigator",
        "description": (
            "Standalone graph-native causal localisation and bounded causal "
            "repair investigator: audits prior experiment controls, reproduces "
            "fresh failures in disposable forks, keeps competing structural "
            "hypotheses, judges one-link graph interventions with fresh "
            "rescue/reversal and controls, retains unresolved cases with next "
            "discriminators, and derives/validates an isolated repair candidate "
            "with selective withdrawal/restoration and no auto-promotion."),
        "microtheory": {
            "name": "autonomous_causal_investigator",
            "description": (
                "A prior confirmed-gap verdict with failed matched controls is "
                "an evaluator defect; capability failures are localised by "
                "withdrawal/substitution/restoration of one graph link and "
                "attributed only with independent fresh rescue and reversal."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/autonomous_causal_investigator.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
