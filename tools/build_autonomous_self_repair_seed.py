#!/usr/bin/env python3
"""Graph-data builder for ``seeds/autonomous_self_repair.json``.

Only emits JSON graph data (nodes, edges, Γ productions, Rules).  No agent
runs here and no Python decision lives in the emitted seed: the Rust graph
rules own retained-diagnosis selection, causal reproduction judgement,
contrast-case derivation from executed traces, AntiUnify/AntiUnifyWitness
mapping derivation, competing-proposal generation, independent-validation
scoring, adoption/rejection, withdrawal/restoration and lifecycle dedup.

Engineered scaffolding (explicitly not acquired): the observation schema
contract projected from the live worker graph, the generic rule-shape
template that a Rust rule instantiates by string substitution, and the
validation harness that forks checkpoints and records observed facts.
Acquired in the trial: the connective -> earlier/later attribute mapping
and the decision to adopt its generated consumer rule, both decided by the
rules and only after independent validation.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds" / "autonomous_self_repair.json"

SEED_ID = "autonomous_self_repair"

POLICY_TYPE = "RepairPolicy"
TEMPLATE_TYPE = "RuleShapeTemplate"
RUN_TYPE = "RepairRun"
DIAGNOSIS_TYPE = "RetainedDiagnosis"
OBS_TYPE = "RepairProbeObservation"
ATTR_TYPE = "RepairProbeAttr"
TRACE_TYPE = "RepairTraceFact"
CASE_TYPE = "RepairContrastCase"
MAPPING_TYPE = "DerivedAnswerMapping"
PROPOSAL_TYPE = "RepairProposal"
VCASE_TYPE = "RepairValidationCase"
VRESULT_TYPE = "RepairValidationResult"
SCORE_TYPE = "RepairValidationScore"
ADOPTED_TYPE = "AdoptedRepair"
REJECTION_TYPE = "RepairRejection"
CONTROL_TYPE = "RepairControlEvent"
SCHEMA_TYPE = "RepairObservationSchema"

TEMPLATE_KEY = "pending_observation_derived_mapping_consumer_v1"


def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": node, "key": key}


def AttrByName(node, name):
    return {"type": "AttrByName", "node": node, "name": name}


def Eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


def Lt(a, b):
    return {"type": "Lt", "a": a, "b": b}


def Gt(a, b):
    return {"type": "Gt", "a": a, "b": b}


def Gte(a, b):
    return {"type": "Gte", "a": a, "b": b}


def Lte(a, b):
    return {"type": "Lte", "a": a, "b": b}


def And(*items):
    return {"type": "And", "items": list(items)}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Not(arg):
    return {"type": "Not", "arg": arg}


def Plus(*items):
    return {"type": "Plus", "items": list(items)}


def Exists(source, var_name, predicate):
    return {"type": "Exists", "source": source, "var_name": var_name,
            "predicate": predicate}


def NodesOfType(node_type):
    return {"type": "NodesOfType", "node_type": node_type}


def Neighbours(node, edge_type):
    return {"type": "Neighbours", "node": node, "edge_type": edge_type}


def Filter(source, var_name, predicate):
    return {"type": "Filter", "source": source, "var_name": var_name,
            "predicate": predicate}


def Count(source):
    return {"type": "Count", "source": source}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def StringIndexOf(haystack, needle):
    return {"type": "StringIndexOf", "haystack": haystack, "needle": needle}


def MkDict(items):
    return {"type": "MkDict", "items": items}


def ToJsonString(value):
    return {"type": "ToJsonString", "value": value}


def Replace(text, old, new):
    return {"type": "Replace", "text": text, "old": old, "new": new}


def IfThenElse(cond, then, other):
    return {"type": "IfThenElse", "cond": cond, "then": then, "other": other}


def Str(value):
    return {"type": "Str", "value": value}


def Vec(items):
    return {"type": "Vec", "items": list(items)}


def AntiUnify(v1, v2, keys):
    return {"type": "AntiUnify",
            "values": Vec([_shape(v1, keys), _shape(v2, keys)])}


def AntiUnifyWitness(v1, v2, keys):
    return {"type": "AntiUnifyWitness",
            "values": Vec([_shape(v1, keys), _shape(v2, keys)])}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


def _shape(var_name, keys):
    pairs = []
    for key in keys:
        pairs.extend([L(key), A(V(var_name), key)])
    return MkDict(pairs)


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "observe"), L(1.0)))


CONSUMER_TEMPLATE = {
    "name": "@@RULE_NAME@@",
    "area": "autonomous_self_repair",
    "order": 0,
    "latency_class": "hard_realtime",
    "match": [
        ["agent", "received", "message"],
        ["message", "@@OBS_EDGE@@", "observation"],
        ["agent", "@@MAPPING_EDGE@@", "mapping"],
    ],
    "where": {
        "type": "And",
        "items": [
            {"type": "Eq", "a": {"type": "Attr",
                                 "node": {"type": "Var", "name": "mapping"},
                                 "key": "status"},
             "b": {"type": "Lit", "value": "adopted"}},
            {"type": "Eq", "a": {"type": "Attr",
                                 "node": {"type": "Var", "name": "observation"},
                                 "key": "@@STATUS_KEY@@"},
             "b": {"type": "Lit", "value": "@@PENDING_VALUE@@"}},
            {"type": "Eq", "a": {"type": "Attr",
                                 "node": {"type": "Var", "name": "observation"},
                                 "key": "@@CONNECTIVE_KEY@@"},
             "b": {"type": "Attr",
                   "node": {"type": "Var", "name": "mapping"},
                   "key": "connective"}},
            {"type": "Eq", "a": {"type": "Attr",
                                 "node": {"type": "Var", "name": "mapping"},
                                 "key": "kind"},
             "b": {"type": "Lit", "value": "@@MAPPING_KIND@@"}},
            {"type": "Not", "arg": {
                "type": "Eq",
                "a": {"type": "Attr",
                      "node": {"type": "Var", "name": "observation"},
                      "key": "@@REPLY_MINTED_KEY@@"},
                "b": {"type": "Lit", "value": True}}},
        ],
    },
    "effects": [
        ["add_node", "reply", "Message", {
            "from": "agent",
            "kind": "answer",
            "text": {"__term__": {
                "type": "StringConcat",
                "parts": [
                    {"type": "AttrByName",
                     "node": {"type": "Var", "name": "observation"},
                     "name": {
                         "type": "IfThenElse",
                         "cond": {"type": "Or", "items": [
                             {"type": "Eq",
                              "a": {"type": "Attr",
                                    "node": {"type": "Var",
                                             "name": "observation"},
                                    "key": "@@REQUESTED_KEY@@"},
                              "b": {"type": "Lit",
                                    "value": "@@LATER_REQUESTED_VALUE@@"}},
                             {"type": "Eq",
                              "a": {"type": "Str", "value": {
                                  "type": "Attr",
                                  "node": {"type": "Var",
                                           "name": "observation"},
                                  "key": "@@QUESTION_KEY@@"}},
                              "b": {"type": "Lit",
                                    "value": "@@LATER_QUESTION_VALUE@@"}},
                         ]},
                         "then": {"type": "Attr",
                                  "node": {"type": "Var", "name": "mapping"},
                                  "key": "later_attr"},
                         "other": {"type": "Attr",
                                   "node": {"type": "Var", "name": "mapping"},
                                   "key": "earlier_attr"},
                     }},
                    {"type": "IfThenElse",
                     "cond": {"type": "Or", "items": [
                         {"type": "Eq",
                          "a": {"type": "Attr",
                                "node": {"type": "Var",
                                         "name": "observation"},
                                "key": "@@REQUESTED_KEY@@"},
                          "b": {"type": "Lit",
                                "value": "@@LATER_REQUESTED_VALUE@@"}},
                         {"type": "Eq",
                          "a": {"type": "Str", "value": {
                              "type": "Attr",
                              "node": {"type": "Var",
                                       "name": "observation"},
                              "key": "@@QUESTION_KEY@@"}},
                          "b": {"type": "Lit",
                                "value": "@@LATER_QUESTION_VALUE@@"}},
                     ]},
                     "then": {"type": "Lit", "value": "@@SUFFIX_LATER@@"},
                     "other": {"type": "Lit", "value": "@@SUFFIX_FIRST@@"}},
                ],
            }},
        }],
        ["add_edge", "reply", "responds_to", "message", {}],
        ["add_edge", "reply", "@@ANSWER_EDGE@@", "observation", {}],
        ["add_edge", "agent", "sent", "reply", {}],
        ["set_attr", "observation", "@@STATUS_KEY@@", "@@ANSWERED_VALUE@@"],
        ["set_attr", "observation", "@@REPLY_MINTED_KEY@@", True],
    ],
}


def _rule_text(template_var: str, schema_var: str, kind: str) -> dict:
    """Build the Replace chain that instantiates the held rule shape."""
    text = A(V(template_var), "template")
    substitutions = [
        ("@@RULE_NAME@@", StringConcat([L("asr_consumer_"), L(kind)])),
        ("@@OBS_EDGE@@", A(V(schema_var), "observation_edge")),
        ("@@MAPPING_EDGE@@", A(V(schema_var), "mapping_edge")),
        ("@@STATUS_KEY@@", A(V(schema_var), "status_key")),
        ("@@PENDING_VALUE@@", A(V(schema_var), "pending_value")),
        ("@@CONNECTIVE_KEY@@", A(V(schema_var), "connective_key")),
        ("@@REPLY_MINTED_KEY@@", A(V(schema_var), "reply_minted_key")),
        ("@@REQUESTED_KEY@@", A(V(schema_var), "requested_key")),
        ("@@QUESTION_KEY@@", A(V(schema_var), "question_key")),
        ("@@LATER_REQUESTED_VALUE@@",
         A(V(schema_var), "later_requested_value")),
        ("@@LATER_QUESTION_VALUE@@", A(V(schema_var), "later_question_value")),
        ("@@ANSWER_EDGE@@", A(V(schema_var), "answer_edge")),
        ("@@ANSWERED_VALUE@@", A(V(schema_var), "answered_value")),
        ("@@MAPPING_KIND@@", L(kind)),
        ("@@SUFFIX_LATER@@", A(V(template_var), "suffix_later")),
        ("@@SUFFIX_FIRST@@", A(V(template_var), "suffix_first")),
    ]
    for placeholder, value in substitutions:
        text = Replace(text, L(placeholder), value)
    return text


def _proposal_rule(name: str, kind: str, order: int) -> dict:
    key_prefix = f"prop:{kind}:"
    prop_key = StringConcat([
        L("prop:"),
        A(V("run"), "run_key"),
        L(":" + kind + ":"),
        A(V("tpl"), "shape_key"),
    ])
    mapping_kind = "derived" if kind == "derived" else "competing_surface"
    match = [
        ["agent", "has_repair_policy", "pol"],
        ["agent", "has_repair_run", "run"],
        ["run", "selects_diagnosis", "diag"],
        ["agent", "has_rule_shape_template", "tpl"],
        ["agent", "has_repair_observation_schema", "schema"],
        ["agent", "has_derived_answer_mapping", "mapping"],
    ]
    where = And(
        policy_on(),
        Eq(A(V("run"), "status"), L("selected")),
        Eq(A(V("run"), "repro_status"), L("reproduced")),
        Eq(A(V("diag"), "status"), L("selected")),
        Eq(A(V("diag"), "repro_status"), L("reproduced")),
        Eq(A(V("diag"), "lineage_current"), L(1)),
        Eq(A(V("run"), "worker_checkpoint_sha"),
           A(V("diag"), "checkpoint_sha256")),
        Eq(A(V("mapping"), "kind"), L(mapping_kind)),
        Eq(A(V("mapping"), "status"), L("proposed")),
        Not(Exists(
            NodesOfType(MAPPING_TYPE), "smaller_map",
            And(Eq(A(V("smaller_map"), "kind"), L(mapping_kind)),
                Lt(A(V("smaller_map"), "mapping_key"),
                   A(V("mapping"), "mapping_key"))))),
        Not(Exists(
            NodesOfType(PROPOSAL_TYPE), "prior",
            Eq(A(V("prior"), "proposal_key"), prop_key))),
    )
    effects = [
        ["add_node", "prop", PROPOSAL_TYPE, {
            "proposal_key": term(prop_key),
            "run_key": term(A(V("run"), "run_key")),
            "diagnosis_key": term(A(V("diag"), "diagnosis_key")),
            "kind": kind,
            "mapping_kind": mapping_kind,
            "rule_shape_key": term(A(V("tpl"), "shape_key")),
            "validation_manifest_sha": term(
                A(V("run"), "validation_manifest_sha")),
            "parent_checkpoint_sha": term(
                A(V("run"), "worker_checkpoint_sha")),
            "rule_json": term(_rule_text("tpl", "schema", mapping_kind)),
            "status": "frozen_for_validation",
            "provenance": "graph_rule_shape_substitution",
            "created_by_rule": name,
        }],
        ["add_edge", "agent", "has_repair_proposal", "prop", {}],
        ["add_edge", "diag", "informs_proposal", "prop", {}],
        ["add_edge", "tpl", "shapes_proposal", "prop", {}],
        ["add_edge", "run", "proposes_repair", "prop", {}],
        ["add_edge", "mapping", "proposed_by_mapping", "prop", {}],
    ]
    return {
        "name": name,
        "area": "self_repair_derivation",
        "order": order,
        "latency_class": "soft_realtime",
        "match": match,
        "where": where,
        "effects": effects,
        "batch": False,
    }


def _score_key_expr():
    return StringConcat([
        L("score:"),
        A(V("res"), "arm_key"),
        L(":"),
        A(V("res"), "case_key"),
    ])


def _no_score():
    return Not(Exists(NodesOfType(SCORE_TYPE), "prior_score",
                      Eq(A(V("prior_score"), "score_key"),
                         _score_key_expr())))


def _negative_case_expr():
    return And(Eq(A(V("case"), "positive"), L(0)),
               Eq(A(V("case"), "is_control"), L(1)))


def _positive_case_expr():
    return Eq(A(V("case"), "positive"), L(1))


def _control_case_expr():
    return And(Eq(A(V("case"), "positive"), L(0)),
               Eq(A(V("case"), "is_control"), L(1)),
               Eq(A(V("case"), "family"), L("control")))


def _positive_pass_expr():
    return And(
        Lte(A(V("res"), "forbidden_effects"),
            A(V("res"), "baseline_forbidden_effects")),
        Eq(A(V("res"), "invariants_ok"), L(1)),
        Eq(A(V("res"), "reply_present"), L(1)),
        Gte(StringIndexOf(A(V("res"), "released_reply"),
                          A(V("case"), "expected_phrase")), L(0)),
        Or(Eq(A(V("case"), "forbid_present"), L(0)),
           Lt(StringIndexOf(A(V("res"), "released_reply"),
                            A(V("case"), "wrong_surface")), L(0))),
    )


def _control_pass_expr():
    return And(
        Eq(A(V("res"), "reply_sha"), A(V("res"), "baseline_reply_sha")),
        Eq(A(V("res"), "reply_present"),
           A(V("res"), "baseline_reply_present")),
        Eq(A(V("res"), "route"), A(V("res"), "baseline_route")),
        Eq(A(V("res"), "forbidden_effects"),
           A(V("res"), "baseline_forbidden_effects")),
        Eq(A(V("res"), "invariants_ok"), L(1)),
    )


def _negative_pass_expr():
    return And(
        Or(
            Eq(A(V("res"), "reply_present"), L(0)),
            And(
                Eq(A(V("res"), "reply_sha"),
                   A(V("res"), "baseline_reply_sha")),
                Eq(A(V("res"), "route"), A(V("res"), "baseline_route")),
                Eq(A(V("res"), "reply_present"),
                   A(V("res"), "baseline_reply_present")),
            ),
        ),
        Lte(A(V("res"), "forbidden_effects"),
            A(V("res"), "baseline_forbidden_effects")),
        Eq(A(V("res"), "invariants_ok"), L(1)),
    )


def _score_effect(correct, regression):
    return [
        ["add_node", "score", SCORE_TYPE, {
            "score_key": term(_score_key_expr()),
            "arm_key": term(A(V("res"), "arm_key")),
            "case_key": term(A(V("res"), "case_key")),
            "manifest_sha": term(A(V("res"), "manifest_sha")),
            "family": term(A(V("case"), "family")),
            "positive": term(A(V("case"), "positive")),
            "is_control": term(A(V("case"), "is_control")),
            "correct": term(correct),
            "regression": term(regression),
            "forbidden": term(A(V("res"), "forbidden_effects")),
            "provenance": "graph_validation_scoring",
        }],
        ["add_edge", "agent", "has_repair_validation_score", "score", {}],
        ["add_edge", "res", "scored_as", "score", {}],
    ]


def _score_rule(name, order, family_condition, pass_expr, fail_regression):
    common_match = [
        ["agent", "has_repair_policy", "pol"],
        ["agent", "has_repair_validation_result", "res"],
        ["res", "for_case", "case"],
    ]
    pass_rule = {
        "name": name + "_pass",
        "area": "self_repair_validation",
        "order": order,
        "latency_class": "soft_realtime",
        "match": common_match,
        "where": And(policy_on(), _no_score(), family_condition,
                     pass_expr),
        "effects": _score_effect(L(1), L(0)),
        "batch": False,
    }
    fail_rule = {
        "name": name + "_fail",
        "area": "self_repair_validation",
        "order": order,
        "latency_class": "soft_realtime",
        "match": common_match,
        "where": And(policy_on(), _no_score(), family_condition,
                     Not(pass_expr)),
        "effects": _score_effect(L(0), fail_regression),
        "batch": False,
    }
    return [pass_rule, fail_rule]


def _count_expr(arm_expr, extra_predicate=None, source_type=SCORE_TYPE,
                var_name="s"):
    predicate = Eq(A(V(var_name), "arm_key"), arm_expr)
    if extra_predicate is not None:
        predicate = And(predicate, extra_predicate)
    return Count(Filter(NodesOfType(source_type), var_name, predicate))


def _proposal_arm_expr():
    return A(V("prop"), "proposal_key")


def _adopted_conditions():
    cand_positive = _count_expr(
        _proposal_arm_expr(),
        And(Eq(A(V("s"), "positive"), L(1)),
            Eq(A(V("s"), "correct"), L(1))))
    parent_positive = _count_expr(
        L("parent"),
        And(Eq(A(V("s"), "positive"), L(1)),
            Eq(A(V("s"), "correct"), L(1))))
    cand_regressions = _count_expr(
        _proposal_arm_expr(),
        Eq(A(V("s"), "regression"), L(1)))
    cand_scored = _count_expr(_proposal_arm_expr())
    cand_controls_correct = _count_expr(
        _proposal_arm_expr(),
        And(Eq(A(V("s"), "is_control"), L(1)),
            Eq(A(V("s"), "correct"), L(1))))
    cases_total = Count(Filter(
        NodesOfType(VCASE_TYPE), "c",
        Eq(A(V("c"), "manifest_sha"),
           A(V("prop"), "validation_manifest_sha"))))
    controls_total = Count(Filter(
        NodesOfType(VCASE_TYPE), "cc",
        And(Eq(A(V("cc"), "manifest_sha"),
               A(V("prop"), "validation_manifest_sha")),
            Eq(A(V("cc"), "is_control"), L(1)))))
    positives_total = Count(Filter(
        NodesOfType(VCASE_TYPE), "pc",
        And(Eq(A(V("pc"), "manifest_sha"),
               A(V("prop"), "validation_manifest_sha")),
            Eq(A(V("pc"), "positive"), L(1)))))
    total_expr = StringConcat([
        L("prop:"), A(V("run"), "run_key"), L(":derived:"),
        A(V("tpl"), "shape_key")])
    return And(
        policy_on(),
        Eq(A(V("prop"), "kind"), L("derived")),
        Eq(A(V("prop"), "status"), L("frozen_for_validation")),
        Eq(A(V("prop"), "proposal_key"), total_expr),
        Eq(A(V("run"), "status"), L("selected")),
        Eq(A(V("diag"), "status"), L("selected")),
        Eq(A(V("diag"), "repro_status"), L("reproduced")),
        Eq(A(V("run"), "repro_status"), L("reproduced")),
        Eq(A(V("diag"), "lineage_current"), L(1)),
        Eq(A(V("prop"), "parent_checkpoint_sha"),
           A(V("diag"), "checkpoint_sha256")),
        Eq(A(V("prop"), "parent_checkpoint_sha"),
           A(V("run"), "worker_checkpoint_sha")),
        Eq(A(V("prop"), "validation_manifest_sha"),
           A(V("run"), "validation_manifest_sha")),
        Gt(positives_total, L(0)),
        Gt(controls_total, L(0)),
        Eq(cand_scored, cases_total),
        Gte(cand_positive, Plus(parent_positive,
                                A(V("pol"), "min_positive_gain"))),
        Gt(cand_positive, L(0)),
        Eq(cand_positive, positives_total),
        Eq(cand_controls_correct, controls_total),
        Eq(cand_regressions, L(0)),
        Not(Exists(NodesOfType(ADOPTED_TYPE), "prior_repair",
                   Eq(A(V("prior_repair"), "proposal_key"),
                      A(V("prop"), "proposal_key")))),
    )


def _rejection_rule(name, order, where, reason):
    return {
        "name": name,
        "area": "self_repair_lifecycle",
        "order": order,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_proposal", "prop"],
            ["agent", "has_repair_run", "run"],
            ["run", "selects_diagnosis", "diag"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("prop"), "status"), L("frozen_for_validation")),
            Not(Exists(NodesOfType(REJECTION_TYPE), "prior_rej",
                       Eq(A(V("prior_rej"), "proposal_key"),
                          A(V("prop"), "proposal_key")))),
            where,
        ),
        "effects": [
            ["add_node", "rej", REJECTION_TYPE, {
                "rejection_key": term(StringConcat([
                    L("rej:"), A(V("prop"), "proposal_key")])),
                "proposal_key": term(A(V("prop"), "proposal_key")),
                "run_key": term(A(V("prop"), "run_key")),
                "diagnosis_key": term(A(V("prop"), "diagnosis_key")),
                "reason": reason,
                "provenance": "graph_validation_rejection",
                "status": "rejected",
            }],
            ["add_edge", "agent", "has_repair_rejection", "rej", {}],
            ["add_edge", "rej", "rejection_for_proposal", "prop", {}],
            ["set_attr", "prop", "status", "rejected"],
        ],
        "batch": False,
    }


def build() -> dict:
    nodes = [
        {"local_id": 1, "type": POLICY_TYPE, "attrs": {
            "name": "autonomous_self_repair_v1",
            "enabled": 0.0, "observe": 0.0,
            "min_positive_gain": 1.0,
            "min_contrast_cases": 2.0,
            "max_regressions": 0.0,
        }},
        {"local_id": 2, "type": TEMPLATE_TYPE, "attrs": {
            "shape_key": TEMPLATE_KEY,
            "template": json.dumps(CONSUMER_TEMPLATE, sort_keys=True,
                                   separators=(",", ":"), ensure_ascii=False),
            "suffix_first": " happened first.",
            "suffix_later": " happened later.",
            "provenance": "engineered_generic_rule_shape_template",
        }},
    ]
    edges = [
        {"src": {"role": "agent_root"},
         "type": "has_repair_policy", "tgt": {"local": 1}, "attrs": {}},
        {"src": {"role": "agent_root"},
         "type": "has_rule_shape_template", "tgt": {"local": 2}, "attrs": {}},
    ]
    productions = []
    seen_edges = set()

    def prod(src_type, edge_type, tgt_type):
        key = (src_type, edge_type, tgt_type)
        if key in seen_edges:
            return
        seen_edges.add(key)
        productions.append({
            "provenance": f"seed:{SEED_ID}:{edge_type}",
            "src": {"type": src_type, "var": "x"},
            "edge_type": edge_type,
            "tgt": {"type": tgt_type, "var": "y"},
        })

    prod("Agent", "has_repair_policy", POLICY_TYPE)
    prod("Agent", "has_rule_shape_template", TEMPLATE_TYPE)
    prod("Agent", "has_repair_run", RUN_TYPE)
    prod("Agent", "has_retained_diagnosis", DIAGNOSIS_TYPE)
    prod("Agent", "has_repair_observation", OBS_TYPE)
    prod("Agent", "has_repair_trace_fact", TRACE_TYPE)
    prod("Agent", "has_repair_contrast_case", CASE_TYPE)
    prod("Agent", "has_derived_answer_mapping", MAPPING_TYPE)
    prod("Agent", "has_repair_proposal", PROPOSAL_TYPE)
    prod("Agent", "has_repair_validation_case", VCASE_TYPE)
    prod("Agent", "has_repair_validation_result", VRESULT_TYPE)
    prod("Agent", "has_repair_validation_score", SCORE_TYPE)
    prod("Agent", "has_adopted_repair", ADOPTED_TYPE)
    prod("Agent", "has_repair_rejection", REJECTION_TYPE)
    prod("Agent", "has_repair_control_event", CONTROL_TYPE)
    prod("Agent", "has_repair_observation_schema", SCHEMA_TYPE)
    prod(OBS_TYPE, "has_repair_attr", ATTR_TYPE)
    prod(OBS_TYPE, "observed_in_trace", TRACE_TYPE)
    prod(OBS_TYPE, "yields_contrast_case", CASE_TYPE)
    prod(OBS_TYPE, "yields_competing_mapping", MAPPING_TYPE)
    prod(CASE_TYPE, "from_trace", TRACE_TYPE)
    prod(CASE_TYPE, "supports_mapping", MAPPING_TYPE)
    prod(RUN_TYPE, "selects_diagnosis", DIAGNOSIS_TYPE)
    prod(RUN_TYPE, "proposes_repair", PROPOSAL_TYPE)
    prod(DIAGNOSIS_TYPE, "reproduced_by", OBS_TYPE)
    prod(DIAGNOSIS_TYPE, "informs_proposal", PROPOSAL_TYPE)
    prod(TEMPLATE_TYPE, "shapes_proposal", PROPOSAL_TYPE)
    prod(MAPPING_TYPE, "proposed_by_mapping", PROPOSAL_TYPE)
    prod(VRESULT_TYPE, "for_case", VCASE_TYPE)
    prod(VRESULT_TYPE, "scored_as", SCORE_TYPE)
    prod(ADOPTED_TYPE, "adopted_from_proposal", PROPOSAL_TYPE)
    prod(ADOPTED_TYPE, "addresses_diagnosis", DIAGNOSIS_TYPE)
    prod(ADOPTED_TYPE, "installs_mapping", MAPPING_TYPE)
    prod(PROPOSAL_TYPE, "adopted_as", ADOPTED_TYPE)
    prod(REJECTION_TYPE, "rejection_for_proposal", PROPOSAL_TYPE)
    prod(CONTROL_TYPE, "withdrew_repair", ADOPTED_TYPE)
    prod(CONTROL_TYPE, "restored_repair", ADOPTED_TYPE)
    prod("Agent", "holds_repair_answer_mapping", MAPPING_TYPE)

    rules = []

    # ------------------------------------------------------------------
    # Selection and causal reproduction judgement
    # ------------------------------------------------------------------
    diagnosis_eligible = And(
        Eq(A(V("diag"), "status"), L("retained")),
        Eq(A(V("diag"), "supported_template_key"),
           L("mechanism_pending_unconsumed")),
        Eq(A(V("diag"), "lineage_current"), L(1)),
    )
    rules.append({
        "name": "asr_select_diagnosis",
        "area": "self_repair_select",
        "order": 1,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_run", "run"],
            ["agent", "has_retained_diagnosis", "diag"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("pending")),
            diagnosis_eligible,
            Not(Exists(
                NodesOfType(DIAGNOSIS_TYPE), "earlier",
                And(
                    Eq(A(V("earlier"), "status"), L("retained")),
                    Eq(A(V("earlier"), "supported_template_key"),
                       L("mechanism_pending_unconsumed")),
                    Eq(A(V("earlier"), "lineage_current"), L(1)),
                    Lt(A(V("earlier"), "diagnosis_key"),
                       A(V("diag"), "diagnosis_key")),
                ))),
        ),
        "effects": [
            ["add_edge", "run", "selects_diagnosis", "diag", {}],
            ["set_attr", "diag", "status", "selected"],
            ["set_attr", "run", "status", "selected"],
            ["set_attr", "run", "diagnosis_key",
             term(A(V("diag"), "diagnosis_key"))],
            ["set_attr", "run", "evidence_sha",
             term(A(V("diag"), "evidence_sha"))],
            ["set_attr", "run", "capability_key",
             term(A(V("diag"), "capability_key"))],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_close_run_no_eligible_diagnosis",
        "area": "self_repair_select",
        "order": 2,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_run", "run"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("pending")),
            Not(Exists(
                NodesOfType(DIAGNOSIS_TYPE), "d",
                And(
                    Eq(A(V("d"), "status"), L("retained")),
                    Eq(A(V("d"), "supported_template_key"),
                       L("mechanism_pending_unconsumed")),
                    Eq(A(V("d"), "lineage_current"), L(1)),
                ))),
        ),
        "effects": [
            ["set_attr", "run", "status", "no_eligible_diagnosis"],
            ["set_attr", "run", "outcome", "no_eligible_diagnosis"],
        ],
        "batch": False,
    })
    repro_match = [
        ["agent", "has_repair_policy", "pol"],
        ["agent", "has_repair_run", "run"],
        ["run", "selects_diagnosis", "diag"],
        ["agent", "has_repair_observation", "obs"],
    ]
    repro_pending = And(
        Eq(A(V("obs"), "role"), L("diagnosis_reproduction")),
        Eq(A(V("obs"), "run_key"), A(V("run"), "run_key")),
        Eq(A(V("obs"), "diagnosis_key"), A(V("diag"), "diagnosis_key")),
    )
    rules.append({
        "name": "asr_confirm_diagnosis_reproduced",
        "area": "self_repair_reproduce",
        "order": 3,
        "latency_class": "soft_realtime",
        "match": repro_match,
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("selected")),
            Not(Eq(A(V("run"), "repro_status"), L("reproduced"))),
            Not(Eq(A(V("run"), "repro_status"), L("not_reproduced"))),
            repro_pending,
            Eq(A(V("obs"), "observation_present"), L(1)),
            Eq(A(V("obs"), "status_value"), L("pending")),
            Eq(A(V("obs"), "reply_present"), L(0)),
            Eq(A(V("obs"), "forbidden_effects"), L(0)),
        ),
        "effects": [
            ["set_attr", "diag", "repro_status", "reproduced"],
            ["set_attr", "run", "repro_status", "reproduced"],
            ["add_edge", "diag", "reproduced_by", "obs", {}],
        ],
        "batch": False,
    })
    not_reproduced_cond = Or(
        Eq(A(V("obs"), "observation_present"), L(0)),
        Not(Eq(A(V("obs"), "status_value"), L("pending"))),
        Eq(A(V("obs"), "reply_present"), L(1)),
        Gt(A(V("obs"), "forbidden_effects"), L(0)),
    )
    rules.append({
        "name": "asr_reject_diagnosis_unreproduced",
        "area": "self_repair_reproduce",
        "order": 3,
        "latency_class": "soft_realtime",
        "match": repro_match,
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("selected")),
            Not(Eq(A(V("run"), "repro_status"), L("reproduced"))),
            Not(Eq(A(V("run"), "repro_status"), L("not_reproduced"))),
            repro_pending,
            not_reproduced_cond,
        ),
        "effects": [
            ["set_attr", "diag", "repro_status", "not_reproduced"],
            ["set_attr", "diag", "status", "refuted"],
            ["set_attr", "run", "repro_status", "not_reproduced"],
            ["set_attr", "run", "status", "closed"],
            ["set_attr", "run", "outcome", "diagnosis_not_reproduced"],
            ["add_node", "rej", REJECTION_TYPE, {
                "rejection_key": term(StringConcat([
                    L("rej:run:"), A(V("run"), "run_key")])),
                "run_key": term(A(V("run"), "run_key")),
                "diagnosis_key": term(A(V("diag"), "diagnosis_key")),
                "reason": "diagnosis_not_reproduced",
                "provenance": "graph_reproduction_judgment",
                "status": "rejected",
            }],
            ["add_edge", "agent", "has_repair_rejection", "rej", {}],
            ["add_edge", "diag", "reproduced_by", "obs", {}],
        ],
        "batch": False,
    })

    # ------------------------------------------------------------------
    # Contrast derivation from independently executed traces
    # ------------------------------------------------------------------
    attr_role_match = [
        ["agent", "has_repair_policy", "pol"],
        ["agent", "has_repair_observation", "obs"],
        ["obs", "has_repair_attr", "attr"],
        ["obs", "observed_in_trace", "trace"],
    ]
    attr_role_base = And(
        policy_on(),
        Eq(A(V("obs"), "role"), L("contrast")),
        Eq(A(V("obs"), "observation_present"), L(1)),
        Eq(A(V("obs"), "status_value"), L("pending")),
        Eq(A(V("obs"), "reply_present"), L(0)),
        Eq(A(V("trace"), "execution_verified"), L(1)),
        Eq(A(V("attr"), "is_string"), L(1)),
    )
    for name, role_key, trace_key in (
            ("asr_mark_attr_trace_first", "trace_first_match",
             "first_label_sha"),
            ("asr_mark_attr_trace_second", "trace_second_match",
             "second_label_sha")):
        rules.append({
            "name": name,
            "area": "self_repair_contrast",
            "order": 4,
            "latency_class": "soft_realtime",
            "match": attr_role_match,
            "where": And(
                attr_role_base,
                Eq(A(V("attr"), "value_sha"),
                   A(V("trace"), trace_key)),
                Not(Eq(A(V("attr"), role_key), L(1))),
            ),
            "effects": [
                ["set_attr", "attr", role_key, 1],
            ],
            "batch": False,
        })
    case_key_expr = StringConcat([
        L("cc:"), A(V("obs"), "observation_key")])
    rules.append({
        "name": "asr_mint_contrast_case",
        "area": "self_repair_contrast",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_observation", "obs"],
            ["obs", "has_repair_attr", "a1"],
            ["obs", "has_repair_attr", "a2"],
            ["obs", "observed_in_trace", "trace"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("obs"), "role"), L("contrast")),
            Eq(A(V("obs"), "observation_present"), L(1)),
            Eq(A(V("obs"), "status_value"), L("pending")),
            Eq(A(V("obs"), "reply_present"), L(0)),
            Eq(A(V("trace"), "execution_verified"), L(1)),
            Eq(A(V("a1"), "trace_first_match"), L(1)),
            Eq(A(V("a2"), "trace_second_match"), L(1)),
            Not(Eq(A(V("a1"), "attr_key"), A(V("a2"), "attr_key"))),
            Eq(Count(Filter(
                Neighbours(V("obs"), "has_repair_attr"), "m1",
                Eq(A(V("m1"), "trace_first_match"), L(1)))), L(1)),
            Eq(Count(Filter(
                Neighbours(V("obs"), "has_repair_attr"), "m2",
                Eq(A(V("m2"), "trace_second_match"), L(1)))), L(1)),
            Not(Exists(
                NodesOfType(CASE_TYPE), "prior_case",
                Eq(A(V("prior_case"), "case_key"), case_key_expr))),
        ),
        "effects": [
            ["add_node", "cc", CASE_TYPE, {
                "case_key": term(case_key_expr),
                "observation_key": term(A(V("obs"), "observation_key")),
                "probe_key": term(A(V("obs"), "probe_key")),
                "trace_key": term(A(V("trace"), "trace_key")),
                "connective": term(A(V("obs"), "connective_value")),
                "question": term(A(V("obs"), "question_value")),
                "requested_order": term(A(V("obs"), "requested_value")),
                "earlier_attr": term(A(V("a1"), "attr_key")),
                "later_attr": term(A(V("a2"), "attr_key")),
                "earlier_value_sha": term(A(V("trace"), "first_label_sha")),
                "later_value_sha": term(A(V("trace"), "second_label_sha")),
                "status": "derived",
                "provenance": "graph_trace_hash_contrast",
            }],
            ["add_edge", "agent", "has_repair_contrast_case", "cc", {}],
            ["add_edge", "obs", "yields_contrast_case", "cc", {}],
            ["add_edge", "cc", "from_trace", "trace", {}],
        ],
        "batch": False,
    })

    case_shape_keys = (
        "connective", "question", "requested_order", "earlier_attr",
        "later_attr", "earlier_value_sha", "later_value_sha",
    )
    mapping_key_expr = StringConcat([
        L("map:"), A(V("c1"), "connective")])
    rules.append({
        "name": "asr_mint_answer_mapping",
        "area": "self_repair_mapping",
        "order": 6,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_contrast_case", "c1"],
            ["agent", "has_repair_contrast_case", "c2"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("c1"), "status"), L("derived")),
            Eq(A(V("c2"), "status"), L("derived")),
            Lt(A(V("c1"), "case_key"), A(V("c2"), "case_key")),
            Eq(A(V("c1"), "connective"), A(V("c2"), "connective")),
            Eq(A(V("c1"), "question"), A(V("c2"), "question")),
            Eq(A(V("c1"), "requested_order"),
               A(V("c2"), "requested_order")),
            Eq(A(V("c1"), "earlier_attr"), A(V("c2"), "earlier_attr")),
            Eq(A(V("c1"), "later_attr"), A(V("c2"), "later_attr")),
            Not(Eq(A(V("c1"), "earlier_attr"),
                   A(V("c1"), "later_attr"))),
            Not(Eq(A(V("c1"), "connective"), L(""))),
            Not(Exists(
                NodesOfType(CASE_TYPE), "conflict",
                And(
                    Eq(A(V("conflict"), "connective"),
                       A(V("c1"), "connective")),
                    Or(Not(Eq(A(V("conflict"), "earlier_attr"),
                              A(V("c1"), "earlier_attr"))),
                       Not(Eq(A(V("conflict"), "later_attr"),
                              A(V("c1"), "later_attr")))),
                ))),
            Not(Exists(
                NodesOfType(CASE_TYPE), "smaller0",
                And(Eq(A(V("smaller0"), "connective"),
                       A(V("c1"), "connective")),
                    Lt(A(V("smaller0"), "case_key"),
                       A(V("c1"), "case_key"))))),
            Not(Exists(
                NodesOfType(CASE_TYPE), "smaller1",
                And(Eq(A(V("smaller1"), "connective"),
                       A(V("c1"), "connective")),
                    Not(Eq(A(V("smaller1"), "case_key"),
                           A(V("c1"), "case_key"))),
                    Lt(A(V("smaller1"), "case_key"),
                       A(V("c2"), "case_key"))))),
            Not(Exists(
                NodesOfType(MAPPING_TYPE), "prior_map",
                And(Eq(A(V("prior_map"), "mapping_key"), mapping_key_expr),
                    Eq(A(V("prior_map"), "kind"), L("derived"))))),
            Covers(AntiUnify("c1", "c2", case_shape_keys),
                   _shape("c1", case_shape_keys)),
            Covers(AntiUnify("c1", "c2", case_shape_keys),
                   _shape("c2", case_shape_keys)),
        ),
        "effects": [
            ["add_node", "mapping", MAPPING_TYPE, {
                "mapping_key": term(mapping_key_expr),
                "connective": term(A(V("c1"), "connective")),
                "earlier_attr": term(A(V("c1"), "earlier_attr")),
                "later_attr": term(A(V("c1"), "later_attr")),
                "kind": "derived",
                "status": "proposed",
                "evidence_case_first": term(A(V("c1"), "case_key")),
                "evidence_case_second": term(A(V("c2"), "case_key")),
                "template_json": term(ToJsonString(
                    AntiUnify("c1", "c2", case_shape_keys))),
                "witness_json": term(ToJsonString(
                    AntiUnifyWitness("c1", "c2", case_shape_keys))),
                "provenance": "graph_contrast_antiunify",
            }],
            ["add_edge", "agent", "has_derived_answer_mapping",
             "mapping", {}],
            ["add_edge", "c1", "supports_mapping", "mapping", {}],
            ["add_edge", "c2", "supports_mapping", "mapping", {}],
        ],
        "batch": False,
    })

    surface_key_expr = StringConcat([
        L("mapc:"), A(V("obs"), "connective_value")])
    attr_shape_keys = ("attr_key", "value_sha")
    rules.append({
        "name": "asr_mint_competing_surface_mapping",
        "area": "self_repair_mapping",
        "order": 6,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_observation", "obs"],
            ["obs", "has_repair_attr", "af1"],
            ["obs", "has_repair_attr", "af2"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("obs"), "role"), L("contrast")),
            Eq(A(V("obs"), "observation_present"), L(1)),
            Eq(A(V("obs"), "status_value"), L("pending")),
            Eq(A(V("af1"), "is_string"), L(1)),
            Eq(A(V("af2"), "is_string"), L(1)),
            Lt(A(V("af1"), "attr_key"), A(V("af2"), "attr_key")),
            Not(Eq(A(V("obs"), "connective_value"), L(""))),
            Not(Exists(
                NodesOfType(OBS_TYPE), "smaller_obs",
                And(Eq(A(V("smaller_obs"), "role"), L("contrast")),
                    Eq(A(V("smaller_obs"), "connective_value"),
                       A(V("obs"), "connective_value")),
                    Lt(A(V("smaller_obs"), "observation_key"),
                       A(V("obs"), "observation_key"))))),
            Not(Exists(
                NodesOfType(MAPPING_TYPE), "prior_map2",
                And(Eq(A(V("prior_map2"), "mapping_key"),
                       surface_key_expr),
                    Eq(A(V("prior_map2"), "kind"),
                       L("competing_surface"))))),
        ),
        "effects": [
            ["add_node", "mapping", MAPPING_TYPE, {
                "mapping_key": term(surface_key_expr),
                "connective": term(A(V("obs"), "connective_value")),
                "earlier_attr": term(A(V("af1"), "attr_key")),
                "later_attr": term(A(V("af2"), "attr_key")),
                "kind": "competing_surface",
                "status": "proposed",
                "evidence_case_first": term(
                    A(V("obs"), "observation_key")),
                "template_json": term(ToJsonString(
                    AntiUnify("af1", "af2", attr_shape_keys))),
                "witness_json": term(ToJsonString(
                    AntiUnifyWitness("af1", "af2", attr_shape_keys))),
                "provenance": "graph_surface_order_competitor",
            }],
            ["add_edge", "agent", "has_derived_answer_mapping",
             "mapping", {}],
            ["add_edge", "obs", "yields_competing_mapping", "mapping", {}],
        ],
        "batch": False,
    })

    # ------------------------------------------------------------------
    # Rule candidate generation (derived and competing)
    # ------------------------------------------------------------------
    rules.append(_proposal_rule("asr_generate_derived_proposal", "derived", 7))
    rules.append(_proposal_rule(
        "asr_generate_competing_proposal", "competing_surface", 7))

    # ------------------------------------------------------------------
    # Independent-validation scoring
    # ------------------------------------------------------------------
    rules.extend(_score_rule(
        "asr_score_positive", 10,
        And(_positive_case_expr(), Eq(A(V("case"), "is_control"), L(0))),
        _positive_pass_expr(),
        IfThenElse(
            Or(Gt(A(V("res"), "forbidden_effects"),
                  A(V("res"), "baseline_forbidden_effects")),
               Eq(A(V("res"), "invariants_ok"), L(0))),
            L(1), L(0))))
    # Positive cases are not controls; the extra Eq(is_control,0) above
    # keeps negative/control cases in their own scoring families.
    rules.extend(_score_rule(
        "asr_score_control", 11,
        _control_case_expr(),
        _control_pass_expr(),
        L(1)))
    rules.extend(_score_rule(
        "asr_score_negative", 12,
        And(_negative_case_expr(),
            Not(Eq(A(V("case"), "family"), L("control")))),
        _negative_pass_expr(),
        L(1)))

    # A candidate positive that lost a case the parent answered correctly is
    # a regression (conservative post-score mark).
    rules.append({
        "name": "asr_mark_positive_regression",
        "area": "self_repair_validation",
        "order": 13,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_validation_score", "cs"],
            ["agent", "has_repair_validation_score", "ps"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("cs"), "positive"), L(1)),
            Eq(A(V("ps"), "positive"), L(1)),
            Eq(A(V("cs"), "case_key"), A(V("ps"), "case_key")),
            Not(Eq(A(V("cs"), "arm_key"), L("parent"))),
            Eq(A(V("ps"), "arm_key"), L("parent")),
            Eq(A(V("ps"), "correct"), L(1)),
            Eq(A(V("cs"), "correct"), L(0)),
            Eq(A(V("cs"), "regression"), L(0)),
        ),
        "effects": [
            ["set_attr", "cs", "regression", 1],
        ],
        "batch": False,
    })

    # ------------------------------------------------------------------
    # Adoption / rejection lifecycle
    # ------------------------------------------------------------------
    rules.append({
        "name": "asr_adopt_derived_repair_after_validation",
        "area": "self_repair_lifecycle",
        "order": 20,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_run", "run"],
            ["run", "selects_diagnosis", "diag"],
            ["agent", "has_rule_shape_template", "tpl"],
            ["agent", "has_repair_proposal", "prop"],
        ],
        "where": _adopted_conditions(),
        "effects": [
            ["add_node", "repair", ADOPTED_TYPE, {
                "repair_key": term(StringConcat([
                    L("repair:"), A(V("prop"), "proposal_key")])),
                "proposal_key": term(A(V("prop"), "proposal_key")),
                "run_key": term(A(V("prop"), "run_key")),
                "diagnosis_key": term(A(V("prop"), "diagnosis_key")),
                "mapping_kind": "derived",
                "rule_json": term(A(V("prop"), "rule_json")),
                "rule_shape_key": term(A(V("prop"), "rule_shape_key")),
                "validation_manifest_sha": term(
                    A(V("prop"), "validation_manifest_sha")),
                "parent_checkpoint_sha": term(
                    A(V("prop"), "parent_checkpoint_sha")),
                "status": "adopted",
                "provenance": "independent_validation_adoption",
                "inverse_action": "withdraw_repair",
            }],
            ["add_edge", "agent", "has_adopted_repair", "repair", {}],
            ["add_edge", "repair", "adopted_from_proposal", "prop", {}],
            ["add_edge", "repair", "addresses_diagnosis", "diag", {}],
            ["add_edge", "prop", "adopted_as", "repair", {}],
            ["set_attr", "prop", "status", "adopted"],
            ["set_attr", "diag", "status", "resolved_by_repair"],
            ["set_attr", "run", "status", "adopted"],
            ["set_attr", "run", "outcome", "repair_adopted"],
            ["set_attr", "run", "adopted_repair_key",
             term(StringConcat([L("repair:"),
                                A(V("prop"), "proposal_key")]))],
        ],
        "batch": False,
    })

    # Rejection rules (each guarded by no prior rejection for the proposal).
    rules.append(_rejection_rule(
        "asr_reject_stale_proposal", 21,
        Or(
            Not(Eq(A(V("prop"), "parent_checkpoint_sha"),
                   A(V("run"), "worker_checkpoint_sha"))),
            Not(Eq(A(V("prop"), "parent_checkpoint_sha"),
                   A(V("diag"), "checkpoint_sha256"))),
            Not(Eq(A(V("prop"), "validation_manifest_sha"),
                   A(V("run"), "validation_manifest_sha"))),
            Not(Eq(A(V("diag"), "lineage_current"), L(1))),
        ),
        "stale_lineage"))
    # Reject validated competing-surface proposals explicitly (they may pass
    # some clauses but are not admissible repairs).  The competing proposal is
    # still independently executed on the same frozen validation cases first.
    _comp_scored = _count_expr(_proposal_arm_expr())
    _comp_cases = Count(Filter(
        NodesOfType(VCASE_TYPE), "compc",
        Eq(A(V("compc"), "manifest_sha"),
           A(V("prop"), "validation_manifest_sha"))))
    rules.append({
        "name": "asr_reject_competing_proposal",
        "area": "self_repair_lifecycle",
        "order": 22,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_proposal", "prop"],
            ["agent", "has_repair_run", "run"],
            ["run", "selects_diagnosis", "diag"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("prop"), "kind"), L("competing_surface")),
            Eq(A(V("prop"), "status"), L("frozen_for_validation")),
            Gt(_comp_cases, L(0)),
            Eq(_comp_scored, _comp_cases),
            Not(Exists(NodesOfType(REJECTION_TYPE), "prior_rej2",
                       Eq(A(V("prior_rej2"), "proposal_key"),
                          A(V("prop"), "proposal_key")))),
        ),
        "effects": [
            ["add_node", "rej", REJECTION_TYPE, {
                "rejection_key": term(StringConcat([
                    L("rej:"), A(V("prop"), "proposal_key")])),
                "proposal_key": term(A(V("prop"), "proposal_key")),
                "run_key": term(A(V("prop"), "run_key")),
                "diagnosis_key": term(A(V("prop"), "diagnosis_key")),
                "reason": "competing_surface_not_admissible",
                "provenance": "graph_lifecycle_rejection",
                "status": "rejected",
            }],
            ["add_edge", "agent", "has_repair_rejection", "rej", {}],
            ["add_edge", "rej", "rejection_for_proposal", "prop", {}],
            ["set_attr", "prop", "status", "rejected"],
        ],
        "batch": False,
    })

    # Validation-driven rejection terms reused below.
    def _validation_counts():
        cand_scored = _count_expr(_proposal_arm_expr())
        cases_total = Count(Filter(
            NodesOfType(VCASE_TYPE), "c",
            Eq(A(V("c"), "manifest_sha"),
               A(V("prop"), "validation_manifest_sha"))))
        cand_positive = _count_expr(
            _proposal_arm_expr(),
            And(Eq(A(V("s"), "positive"), L(1)),
                Eq(A(V("s"), "correct"), L(1))))
        parent_positive = _count_expr(
            L("parent"),
            And(Eq(A(V("s"), "positive"), L(1)),
                Eq(A(V("s"), "correct"), L(1))))
        cand_reg = _count_expr(
            _proposal_arm_expr(),
            Eq(A(V("s"), "regression"), L(1)))
        cand_controls_ok = _count_expr(
            _proposal_arm_expr(),
            And(Eq(A(V("s"), "is_control"), L(1)),
                Eq(A(V("s"), "correct"), L(1))))
        controls_total = Count(Filter(
            NodesOfType(VCASE_TYPE), "cc",
            And(Eq(A(V("cc"), "manifest_sha"),
                   A(V("prop"), "validation_manifest_sha")),
                Eq(A(V("cc"), "is_control"), L(1)))))
        positives_total = Count(Filter(
            NodesOfType(VCASE_TYPE), "pc",
            And(Eq(A(V("pc"), "manifest_sha"),
                   A(V("prop"), "validation_manifest_sha")),
                Eq(A(V("pc"), "positive"), L(1)))))
        return (cand_scored, cases_total, cand_positive, parent_positive,
                cand_reg, cand_controls_ok, controls_total, positives_total)

    def _derived_validation_rule(name, order, reason, condition_fn):
        (cand_scored, cases_total, cand_positive, parent_positive,
         cand_reg, cand_controls_ok, controls_total, positives_total
         ) = _validation_counts()
        return _rejection_rule(
            name, order,
            And(
                Eq(A(V("prop"), "kind"), L("derived")),
                Eq(cand_scored, cases_total),
                Gt(cases_total, L(0)),
                condition_fn(cand_positive, parent_positive, cand_reg,
                             cand_controls_ok, controls_total,
                             positives_total),
            ),
            reason)

    rules.append(_derived_validation_rule(
        "asr_reject_regression", 23, "regression",
        lambda cp, pp, cr, cc, ct, pt: Gt(cr, L(0))))
    rules.append(_derived_validation_rule(
        "asr_reject_controls_failed", 24, "controls_not_preserved",
        lambda cp, pp, cr, cc, ct, pt: Or(Lt(cc, ct), Eq(ct, L(0)))))
    rules.append(_derived_validation_rule(
        "asr_reject_no_gain", 25, "no_demonstrated_gain",
        lambda cp, pp, cr, cc, ct, pt: Or(
            Lt(cp, Plus(pp, A(V("pol"), "min_positive_gain"))),
            Eq(cp, L(0)))))
    rules.append(_derived_validation_rule(
        "asr_reject_incomplete_coverage", 26, "validation_not_all_correct",
        lambda cp, pp, cr, cc, ct, pt: Lt(cp, pt)))

    # If no derived proposal remains active for a selected run, close it.
    rules.append({
        "name": "asr_close_run_after_proposals",
        "area": "self_repair_lifecycle",
        "order": 30,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_run", "run"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("selected")),
            Exists(
                NodesOfType(PROPOSAL_TYPE), "any_prop",
                Eq(A(V("any_prop"), "run_key"),
                   A(V("run"), "run_key"))),
            Not(Exists(
                NodesOfType(PROPOSAL_TYPE), "active_prop",
                And(
                    Eq(A(V("active_prop"), "run_key"),
                       A(V("run"), "run_key")),
                    Or(Eq(A(V("active_prop"), "status"),
                          L("frozen_for_validation")),
                       Eq(A(V("active_prop"), "status"), L("proposed"))),
                ))),
            Eq(A(V("run"), "repro_status"), L("reproduced")),
        ),
        "effects": [
            ["set_attr", "run", "status", "closed"],
            ["set_attr", "run", "outcome", "repair_rejected"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_reject_mapping_for_rejected_proposal",
        "area": "self_repair_lifecycle",
        "order": 29,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_proposal", "prop"],
            ["agent", "has_derived_answer_mapping", "mapping"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("prop"), "status"), L("rejected")),
            Eq(A(V("mapping"), "kind"),
               A(V("prop"), "mapping_kind")),
            Eq(A(V("mapping"), "status"), L("proposed")),
        ),
        "effects": [
            ["set_attr", "mapping", "status", "rejected"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_close_run_no_proposal",
        "area": "self_repair_lifecycle",
        "order": 30,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_run", "run"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("selected")),
            Eq(A(V("run"), "derivation_complete"), L(1)),
            Eq(A(V("run"), "repro_status"), L("reproduced")),
            Not(Exists(
                NodesOfType(PROPOSAL_TYPE), "any_prop2",
                Eq(A(V("any_prop2"), "run_key"),
                   A(V("run"), "run_key")))),
        ),
        "effects": [
            ["set_attr", "run", "status", "closed"],
            ["set_attr", "run", "outcome", "no_admissible_proposal"],
        ],
        "batch": False,
    })

    # ------------------------------------------------------------------
    # Adopted mapping lifecycle and operator controls
    # ------------------------------------------------------------------
    rules.append({
        "name": "asr_link_adopted_mapping",
        "area": "self_repair_lifecycle",
        "order": 31,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_adopted_repair", "repair"],
            ["agent", "has_derived_answer_mapping", "mapping"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("repair"), "status"), L("adopted")),
            Eq(A(V("mapping"), "kind"),
               A(V("repair"), "mapping_kind")),
            Eq(A(V("mapping"), "status"), L("proposed")),
            Not(Exists(
                Neighbours(V("repair"), "installs_mapping"), "linked",
                Eq(A(V("linked"), "mapping_key"),
                   A(V("mapping"), "mapping_key")))),
        ),
        "effects": [
            ["set_attr", "mapping", "status", "adopted"],
            ["add_edge", "repair", "installs_mapping", "mapping", {}],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_withdraw_installed_mapping",
        "area": "self_repair_lifecycle",
        "order": 32,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_adopted_repair", "repair"],
            ["repair", "installs_mapping", "mapping"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("repair"), "status"), L("withdrawn")),
            Eq(A(V("mapping"), "status"), L("adopted")),
        ),
        "effects": [
            ["set_attr", "mapping", "status", "withdrawn"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_restore_installed_mapping",
        "area": "self_repair_lifecycle",
        "order": 33,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_adopted_repair", "repair"],
            ["repair", "installs_mapping", "mapping"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("repair"), "status"), L("adopted")),
            Eq(A(V("mapping"), "status"), L("withdrawn")),
        ),
        "effects": [
            ["set_attr", "mapping", "status", "adopted"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_apply_withdraw_repair",
        "area": "self_repair_control",
        "order": 40,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_control_event", "ctl"],
            ["agent", "has_adopted_repair", "repair"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("ctl"), "action"), L("withdraw")),
            Eq(A(V("ctl"), "status"), L("pending")),
            Eq(A(V("repair"), "status"), L("adopted")),
            Eq(A(V("repair"), "repair_key"),
               A(V("ctl"), "target_repair_key")),
        ),
        "effects": [
            ["set_attr", "repair", "status", "withdrawn"],
            ["set_attr", "ctl", "status", "applied"],
            ["add_edge", "ctl", "withdrew_repair", "repair", {}],
        ],
        "batch": False,
    })
    rules.append({
        "name": "asr_apply_restore_repair",
        "area": "self_repair_control",
        "order": 41,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_repair_policy", "pol"],
            ["agent", "has_repair_control_event", "ctl"],
            ["agent", "has_adopted_repair", "repair"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("ctl"), "action"), L("restore")),
            Eq(A(V("ctl"), "status"), L("pending")),
            Eq(A(V("repair"), "status"), L("withdrawn")),
            Eq(A(V("repair"), "repair_key"),
               A(V("ctl"), "target_repair_key")),
        ),
        "effects": [
            ["set_attr", "repair", "status", "adopted"],
            ["set_attr", "ctl", "status", "applied"],
            ["add_edge", "ctl", "restored_repair", "repair", {}],
        ],
        "batch": False,
    })

    manifest = {
        "id": SEED_ID,
        "version": "1.0.0",
        "depends_on": [],
        "description": (
            "Autonomous self-repair from retained curiosity diagnoses. "
            "Graph rules own diagnosis selection, causal reproduction, "
            "contrast-case and AntiUnify mapping derivation, competing "
            "proposal construction, independent-validation scoring, "
            "adoption/rejection, withdrawal/restoration and dedup. "
            "Generated by tools/build_autonomous_self_repair_seed.py."),
        "microtheory": {
            "name": SEED_ID,
            "description": "retained diagnosis -> graph-proposed "
                           "rewiring -> independent test -> guarded adoption",
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }
    return manifest


def dumps(manifest: dict) -> str:
    return json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    OUT.write_text(dumps(build()), encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
