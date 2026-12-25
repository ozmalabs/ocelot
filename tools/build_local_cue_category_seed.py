#!/usr/bin/env python3
"""Authoring helper emitting seeds/local_cue_category_learning.json.

Graph data only: no agent runs here. The emitted seed declares generic local
cue-category acquisition rules: graph gaps, observed-outcome projection,
AntiUnify/AntiUnifyWitness proposals from two independent observed outcome
episodes, independent replay verdicts, adoption, structural-context
identification of unseen verb cues, preserved-polarity/modality/qualifier
Proposition materialization, qualified abstention, session-scoped answers and
Gamma productions. Cases, answers and expected labels are not part of this
seed.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OPERATION = "bind_attribution_cue_category"
ROLE_OPERATION = "bind_attribution_source_role_by_cue_scope_shape"
POLICY_TYPE = "LocalCueCategoryPolicy"
STATEMENT_TYPE = "LocalCueStatement"
SOURCE_TYPE = "LocalCueSource"
CUE_TYPE = "LocalCueCue"
TOKEN_TYPE = "LocalCueToken"
QUERY_TYPE = "LocalCueQuery"
OUTCOME_TYPE = "LocalCueOutcome"
OBSERVED_TYPE = "LocalCueObservedRole"
PROPOSAL_TYPE = "LocalCueCategoryProposal"
LINK_TYPE = "LocalCueAttributionLink"
GAP_TYPE = "LocalCueGap"
ROLE_TYPE = "CueRoleCategory"


def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": node, "key": key}


def Eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


def And(*items):
    return {"type": "And", "items": list(items)}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Not(arg):
    return {"type": "Not", "arg": arg}


def Gt(a, b):
    return {"type": "Gt", "a": a, "b": b}


def Exists(source, var_name, predicate):
    return {"type": "Exists", "source": source, "var_name": var_name,
            "predicate": predicate}


def NodesOfType(node_type):
    return {"type": "NodesOfType", "node_type": node_type}


def Neighbours(node, edge_type):
    return {"type": "Neighbours", "node": node, "edge_type": edge_type}


def Count(source):
    return {"type": "Count", "source": source}


def Filter(source, var_name, predicate):
    return {"type": "Filter", "source": source, "var_name": var_name,
            "predicate": predicate}


def ToJsonString(value):
    return {"type": "ToJsonString", "value": value}


def Vec(items):
    return {"type": "Vec", "items": items}


def MkDict(pairs):
    return {"type": "MkDict", "items": pairs}


def DictGet(dict_term, key):
    return {"type": "DictGet", "dict": dict_term, "key": L(key)}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def AntiUnify(v1, v2, keys):
    return {"type": "AntiUnify", "values": Vec([shape(v1, keys),
                                               shape(v2, keys)]),
            "wild": "·?·"}


def AntiUnifyWitness(v1, v2, keys):
    return {"type": "AntiUnifyWitness",
            "values": Vec([shape(v1, keys), shape(v2, keys)]),
            "wild": "·?·"}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


def shape(var_name, keys):
    pairs = []
    for key in keys:
        pairs.extend([L(key), A(V(var_name), key)])
    return MkDict(pairs)


def term(value):
    return {"__term__": value}


CUE_SHAPE_KEYS = (
    "surface_lower", "cue_surface_lower", "source_rank", "scope_depth",
    "cue_polarity", "cue_modality_surface", "cue_qualifier_surface",
    "claim_content_lower", "claim_polarity",
)
OUTCOME_SHAPE_KEYS = (
    "cue_surface_lower", "relation_role", "outcome_kind", "cue_polarity",
    "cue_modality_surface", "cue_qualifier_surface", "source_surface_lower",
    "claim_content_lower", "scope_depth", "source_rank",
)


def _replay_rules():
    """Pass/fail replay verdict rules and adoption rule (generic)."""
    pass_where = And(
        Eq(A(V("lesson"), "lesson_kind"), L("local_cue_category_binding")),
        Eq(A(V("lesson"), "status"), L("staged")),
        Eq(A(V("proposal"), "status"), L("frozen_for_replay")),
        Eq(A(V("witness"), "outcome"), L("passed")),
        Eq(A(V("witness"), "passed_cases"), A(V("witness"), "total_cases")),
        Gt(A(V("witness"), "total_cases"), L(0)),
    )
    fail_where = And(
        Eq(A(V("lesson"), "lesson_kind"), L("local_cue_category_binding")),
        Eq(A(V("lesson"), "status"), L("staged")),
        Eq(A(V("proposal"), "status"), L("frozen_for_replay")),
        Or(Eq(A(V("witness"), "outcome"), L("failed")),
           Not(Eq(A(V("witness"), "passed_cases"),
                  A(V("witness"), "total_cases")))),
    )
    base_match = [
        ["lesson", "tests_construction_proposal", "proposal"],
        ["lesson", "has_construction_witness", "witness"],
    ]
    pass_rule = {
        "name": "lcc_record_cue_category_replay_passed",
        "area": "cue_category_learning",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": base_match,
        "where": pass_where,
        "effects": [
            ["add_node", "replay", "LessonReplay", {
                "outcome": "passed",
                "validation_kind": "independent_local_cue_category",
                "evaluator_id": term(A(V("witness"), "evaluator_id")),
                "passed_cases": term(A(V("witness"), "passed_cases")),
                "total_cases": term(A(V("witness"), "total_cases")),
                "provenance": "observed_outcome",
                "relation_role": term(A(V("lesson"), "relation_role")),
                "binding_cue_surface": term(
                    A(V("lesson"), "binding_cue_surface")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "lesson", "validated_by", "replay", {}],
            ["set_attr", "lesson", "status", "replayed_passed"],
            ["set_attr", "lesson", "alignment_status",
             "aligned_by_independent_cue_category_replay"],
            ["set_attr", "proposal", "status", "replayed_passed"],
        ],
        "batch": False,
    }
    fail_rule = {
        "name": "lcc_record_cue_category_replay_failed",
        "area": "cue_category_learning",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": base_match,
        "where": fail_where,
        "effects": [
            ["add_node", "replay", "LessonReplay", {
                "outcome": "failed",
                "validation_kind": "independent_local_cue_category",
                "evaluator_id": term(A(V("witness"), "evaluator_id")),
                "passed_cases": term(A(V("witness"), "passed_cases")),
                "total_cases": term(A(V("witness"), "total_cases")),
                "failure_reason": term(A(V("witness"), "failure_reason")),
                "provenance": "observed_outcome",
                "relation_role": term(A(V("lesson"), "relation_role")),
                "binding_cue_surface": term(
                    A(V("lesson"), "binding_cue_surface")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "lesson", "validated_by", "replay", {}],
            ["set_attr", "lesson", "status", "blocked"],
            ["set_attr", "lesson", "verdict",
             "rejected_by_independent_local_cue_replay"],
            ["set_attr", "proposal", "status", "rejected_by_replay"],
        ],
        "batch": False,
    }
    adopt_rule = {
        "name": "lcc_adopt_cue_category_binding_after_replay",
        "area": "cue_category_learning",
        "order": 6,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "validated_by", "replay"],
        ],
        "where": And(
            Eq(A(V("pol"), "enabled"), L(1.0)),
            Eq(A(V("lesson"), "lesson_kind"),
               L("local_cue_category_binding")),
            Eq(A(V("lesson"), "status"), L("replayed_passed")),
            Eq(A(V("proposal"), "status"), L("replayed_passed")),
            Eq(A(V("replay"), "outcome"), L("passed")),
            Eq(A(V("replay"), "passed_cases"), A(V("replay"), "total_cases")),
            Gt(A(V("replay"), "total_cases"), L(0)),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"),
                       "existing_binding", And(
                           Eq(A(V("existing_binding"), "operation"),
                              L(OPERATION)),
                           Eq(A(V("existing_binding"), "lesson_key"),
                              A(V("lesson"), "lesson_key")),
                       ))),
        ),
        "effects": [
            ["add_node", "construction", "LearnedInstructionConstruction", {
                "status": "adopted",
                "operation": OPERATION,
                "name": "local cue category binding",
                "relation_role": term(A(V("proposal"), "relation_role")),
                "relation_role_name": term(
                    A(V("proposal"), "relation_role_name")),
                "proposition_predicate": term(
                    A(V("proposal"), "proposition_predicate")),
                "commitment": term(A(V("proposal"), "commitment")),
                "outcome_kind": term(A(V("proposal"), "outcome_kind")),
                "binding_cue_surface": term(
                    A(V("proposal"), "binding_cue_surface")),
                "template_json": term(A(V("proposal"), "template_json")),
                "witness_json": term(A(V("proposal"), "witness_json")),
                "provenance": "observed_outcome",
                "evaluator_id": term(A(V("replay"), "evaluator_id")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "agent",
             "holds_learned_instruction_construction", "construction", {}],
            ["add_edge", "proposal", "realizes_as", "construction", {}],
            ["add_edge", "construction", "derived_from", "lesson", {}],
            ["set_attr", "lesson", "status", "adopted"],
            ["set_attr", "proposal", "status", "adopted"],
        ],
        "batch": False,
    }
    return [pass_rule, fail_rule, adopt_rule]


def build():
    policy = {
        "local_id": 1, "type": POLICY_TYPE,
        "attrs": {"name": "local_cue_category_learning_v1",
                  "enabled": 0.0, "observe": 0.0},
    }
    reporter = {
        "local_id": 2, "type": ROLE_TYPE,
        "attrs": {
            "name": "reporter", "match_surface": "reporter",
            "relation_role": "reporter",
            "proposition_predicate": "reported_speech",
            "commitment": "public_report",
            "outcome_kind": "public_delivery",
            "description": "source whose attribution reports a claim",
        },
    }
    holder = {
        "local_id": 3, "type": ROLE_TYPE,
        "attrs": {
            "name": "holder", "match_surface": "holder",
            "relation_role": "belief_holder",
            "proposition_predicate": "attitude:belief",
            "commitment": "private_belief",
            "outcome_kind": "belief_probe_reply",
            "description": "source whose attribution holds a belief",
        },
    }
    rules = []

    # 1. Graph-owned gap for every projected attribution source whose cue has
    # no adopted category binding yet.
    rules.append({
        "name": "lcc_mint_gap_for_unbound_source",
        "area": "cue_category_learning",
        "order": 1,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_statement", "st"],
            ["st", "has_local_cue_source", "src"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("st"), "status"), L("observed")),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"),
                       "bound", And(
                           Eq(A(V("bound"), "status"), L("adopted")),
                           Or(Eq(A(V("bound"), "operation"), L(OPERATION)),
                              Eq(A(V("bound"), "operation"),
                                 L(ROLE_OPERATION))),
                           Eq(A(V("bound"), "binding_cue_surface"),
                              A(V("src"), "cue_surface_lower")),
                       ))),
            Not(Exists(NodesOfType(GAP_TYPE), "prior_gap", And(
                Eq(A(V("prior_gap"), "session_id"),
                   A(V("st"), "session_id")),
                Eq(A(V("prior_gap"), "surface_lower"),
                   A(V("src"), "surface_lower")),
                Eq(A(V("prior_gap"), "source_rank"),
                   A(V("src"), "source_rank")),
                Eq(A(V("prior_gap"), "cue_surface_lower"),
                   A(V("src"), "cue_surface_lower")),
                Eq(A(V("prior_gap"), "claim_content_lower"),
                   A(V("src"), "claim_content_lower")),
            ))),
        ),
        "effects": [
            ["add_node", "gap", GAP_TYPE, {
                "message_id": term(A(V("st"), "message_id")),
                "session_id": term(A(V("st"), "session_id")),
                "surface": term(A(V("src"), "surface")),
                "surface_lower": term(A(V("src"), "surface_lower")),
                "role": term(A(V("src"), "role")),
                "pos": term(A(V("src"), "pos")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "cue_surface_lower": term(
                    A(V("src"), "cue_surface_lower")),
                "cue_pos": term(A(V("src"), "cue_pos")),
                "claim_content_lower": term(
                    A(V("src"), "claim_content_lower")),
                "cue_polarity": term(A(V("src"), "cue_polarity")),
                "cue_modality_surface": term(
                    A(V("src"), "cue_modality_surface")),
                "cue_qualifier_surface": term(
                    A(V("src"), "cue_qualifier_surface")),
                "status": "open",
                "provenance": "graph_local_cue_category_gap",
            }],
            ["add_edge", "agent", "has_local_cue_gap", "gap", {}],
            ["add_edge", "gap", "from_statement", "st", {}],
            ["add_edge", "gap", "about_source", "src", {}],
        ],
        "batch": False,
    })

    # 2. Mechanically match an independently observed outcome event to the
    # unique plain attribution source occurrence it observes (actor + claim +
    # session).  Outcome kind names the observable event, not a role label;
    # the seed's CueRoleCategory node joins outcome_kind -> role.
    rules.append({
        "name": "lcc_link_observed_outcome_to_source",
        "area": "cue_category_learning",
        "order": 2,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_outcome", "oc"],
            ["agent", "has_local_cue_statement", "st"],
            ["st", "has_local_cue_source", "src"],
            ["agent", "has_cue_role_category", "role"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("oc"), "status"), L("observed")),
            Eq(A(V("st"), "status"), L("observed")),
            Eq(A(V("oc"), "session_id"), A(V("st"), "session_id")),
            Eq(A(V("oc"), "actor_surface_lower"),
               A(V("src"), "surface_lower")),
            Eq(A(V("oc"), "claim_content_lower"),
               A(V("src"), "claim_content_lower")),
            Eq(A(V("oc"), "outcome_kind"), A(V("role"), "outcome_kind")),
            Eq(A(V("src"), "cue_polarity"), L("positive")),
            Eq(A(V("src"), "cue_modality_surface"), L("")),
            Eq(A(V("src"), "cue_qualifier_surface"), L("")),
            Eq(Count(Filter(
                NodesOfType(SOURCE_TYPE), "s2", And(
                    Eq(A(V("s2"), "session_id"), A(V("oc"), "session_id")),
                    Eq(A(V("s2"), "surface_lower"),
                       A(V("oc"), "actor_surface_lower")),
                    Eq(A(V("s2"), "claim_content_lower"),
                       A(V("oc"), "claim_content_lower")),
                ))), L(1)),
            Not(Exists(NodesOfType(OBSERVED_TYPE), "prior_obs", And(
                Eq(A(V("prior_obs"), "session_id"),
                   A(V("oc"), "session_id")),
                Eq(A(V("prior_obs"), "outcome_kind"),
                   A(V("oc"), "outcome_kind")),
                Eq(A(V("prior_obs"), "source_surface_lower"),
                   A(V("src"), "surface_lower")),
                Eq(A(V("prior_obs"), "claim_content_lower"),
                   A(V("src"), "claim_content_lower")),
                Eq(A(V("prior_obs"), "cue_surface_lower"),
                   A(V("src"), "cue_surface_lower")),
            ))),
        ),
        "effects": [
            ["add_node", "obs", OBSERVED_TYPE, {
                "event_id": term(A(V("oc"), "event_id")),
                "outcome_kind": term(A(V("oc"), "outcome_kind")),
                "relation_role": term(A(V("role"), "relation_role")),
                "relation_role_name": term(A(V("role"), "name")),
                "proposition_predicate": term(
                    A(V("role"), "proposition_predicate")),
                "commitment": term(A(V("role"), "commitment")),
                "cue_surface_lower": term(
                    A(V("src"), "cue_surface_lower")),
                "source_surface": term(A(V("src"), "surface")),
                "source_surface_lower": term(
                    A(V("src"), "surface_lower")),
                "claim_content_lower": term(
                    A(V("src"), "claim_content_lower")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "source_rank": term(A(V("src"), "source_rank")),
                "session_id": term(A(V("st"), "session_id")),
                "message_id": term(A(V("st"), "message_id")),
                "cue_polarity": term(A(V("src"), "cue_polarity")),
                "cue_modality_surface": term(
                    A(V("src"), "cue_modality_surface")),
                "cue_qualifier_surface": term(
                    A(V("src"), "cue_qualifier_surface")),
                "status": "observed",
                "provenance": "observed_outcome",
            }],
            ["add_edge", "agent", "has_local_cue_observed_role", "obs", {}],
            ["add_edge", "obs", "from_outcome", "oc", {}],
            ["add_edge", "obs", "from_statement", "st", {}],
            ["add_edge", "obs", "from_source", "src", {}],
            ["add_edge", "obs", "observed_category", "role", {}],
        ],
        "batch": False,
    })

    # 3. Two independent observed outcome episodes for the same cue + category
    # propose a reusable cue->category binding via AntiUnify/AntiUnifyWitness.
    anti_out = AntiUnify("oa", "ob", OUTCOME_SHAPE_KEYS)
    witness_out = AntiUnifyWitness("oa", "ob", OUTCOME_SHAPE_KEYS)
    lesson_key_out = ToJsonString(anti_out)
    rules.append({
        "name": "lcc_propose_cue_category_from_outcomes",
        "area": "cue_category_learning",
        "order": 4,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_observed_role", "oa"],
            ["agent", "has_local_cue_observed_role", "ob"],
            ["agent", "has_cue_role_category", "role"],
            ["oa", "from_outcome", "ev_a"],
            ["ob", "from_outcome", "ev_b"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("oa"), "status"), L("observed")),
            Eq(A(V("ob"), "status"), L("observed")),
            Eq(A(V("oa"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("ob"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("oa"), "cue_surface_lower"),
               A(V("ob"), "cue_surface_lower")),
            Eq(A(V("oa"), "outcome_kind"), A(V("role"), "outcome_kind")),
            Eq(A(V("ob"), "outcome_kind"), A(V("role"), "outcome_kind")),
            Not(Eq(A(V("oa"), "event_id"), A(V("ob"), "event_id"))),
            Not(Eq(A(V("oa"), "message_id"), A(V("ob"), "message_id"))),
            Not(Eq(A(V("oa"), "source_surface_lower"),
                   A(V("ob"), "source_surface_lower"))),
            Not(Eq(A(V("oa"), "claim_content_lower"),
                   A(V("ob"), "claim_content_lower"))),
            Gt(A(V("oa"), "message_id"), A(V("ob"), "message_id")),
            Eq(A(V("oa"), "cue_polarity"), L("positive")),
            Eq(A(V("ob"), "cue_polarity"), L("positive")),
            Eq(A(V("oa"), "cue_modality_surface"), L("")),
            Eq(A(V("ob"), "cue_modality_surface"), L("")),
            Eq(A(V("oa"), "cue_qualifier_surface"), L("")),
            Eq(A(V("ob"), "cue_qualifier_surface"), L("")),
            Not(Exists(NodesOfType(OBSERVED_TYPE), "conflict", And(
                Eq(A(V("conflict"), "cue_surface_lower"),
                   A(V("oa"), "cue_surface_lower")),
                Not(Eq(A(V("conflict"), "relation_role"),
                       A(V("role"), "relation_role"))),
            ))),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"),
                       "prior_bind", And(
                           Eq(A(V("prior_bind"), "status"), L("adopted")),
                           Or(Eq(A(V("prior_bind"), "operation"),
                                 L(OPERATION)),
                              Eq(A(V("prior_bind"), "operation"),
                                 L(ROLE_OPERATION))),
                           Eq(A(V("prior_bind"), "binding_cue_surface"),
                              A(V("oa"), "cue_surface_lower")),
                       ))),
            Not(Exists(NodesOfType(PROPOSAL_TYPE), "prior_prop", And(
                Eq(A(V("prior_prop"), "lesson_key"), lesson_key_out),
            ))),
            Not(Exists(NodesOfType("LessonCandidate"), "prior_lesson", And(
                Eq(A(V("prior_lesson"), "lesson_kind"),
                   L("local_cue_category_binding")),
                Eq(A(V("prior_lesson"), "lesson_key"), lesson_key_out),
            ))),
        ),
        "effects": [
            ["add_node", "proposal", PROPOSAL_TYPE, {
                "status": "frozen_for_replay",
                "provenance": "observed_outcome",
                "binding_kind": "attribution_cue_category",
                "relation_role": term(A(V("role"), "relation_role")),
                "relation_role_name": term(A(V("role"), "name")),
                "proposition_predicate": term(
                    A(V("role"), "proposition_predicate")),
                "commitment": term(A(V("role"), "commitment")),
                "outcome_kind": term(A(V("role"), "outcome_kind")),
                "binding_cue_surface": term(
                    A(V("oa"), "cue_surface_lower")),
                "template_json": term(ToJsonString(anti_out)),
                "witness_json": term(ToJsonString(witness_out)),
                "lesson_key": term(lesson_key_out),
                "evidence_event_first": term(A(V("oa"), "event_id")),
                "evidence_event_second": term(A(V("ob"), "event_id")),
                "evidence_message_first": term(
                    A(V("oa"), "message_id")),
                "evidence_message_second": term(
                    A(V("ob"), "message_id")),
            }],
            ["add_node", "lesson", "LessonCandidate", {
                "status": "staged",
                "lesson_kind": "local_cue_category_binding",
                "provenance": "observed_outcome",
                "relation_role": term(A(V("role"), "relation_role")),
                "relation_role_name": term(A(V("role"), "name")),
                "proposition_predicate": term(
                    A(V("role"), "proposition_predicate")),
                "commitment": term(A(V("role"), "commitment")),
                "outcome_kind": term(A(V("role"), "outcome_kind")),
                "binding_cue_surface": term(
                    A(V("oa"), "cue_surface_lower")),
                "template_json": term(ToJsonString(anti_out)),
                "witness_json": term(ToJsonString(witness_out)),
                "lesson_key": term(lesson_key_out),
                "replay_required": 1,
                "alignment_status": "pending_replay",
            }],
            ["add_edge", "agent", "has_local_cue_proposal", "proposal", {}],
            ["add_edge", "agent", "has_local_cue_lesson", "lesson", {}],
            ["add_edge", "proposal", "derived_from_first_observation",
             "oa", {}],
            ["add_edge", "proposal", "derived_from_second_observation",
             "ob", {}],
            ["add_edge", "proposal", "from_outcome_first", "ev_a", {}],
            ["add_edge", "proposal", "from_outcome_second", "ev_b", {}],
            ["add_edge", "lesson", "tests_construction_proposal",
             "proposal", {}],
            ["add_edge", "lesson", "grounded_in_observation_first",
             "oa", {}],
            ["add_edge", "lesson", "grounded_in_observation_second",
             "ob", {}],
        ],
        "batch": False,
    })
    rules.extend(_replay_rules())

    # 4. Unseen cue with identifying observed structure: a novel cue occurrence
    # shares session, source, claim, polarity/modality/qualifier and claim
    # polarity with another observed source whose cue has an adopted binding
    # in a unique role category.  AntiUnify keeps the shared relation context
    # and wildcards the differing cue surface (witness retains the contrast).
    anti_ctx = AntiUnify("u", "k", CUE_SHAPE_KEYS)
    witness_ctx = AntiUnifyWitness("u", "k", CUE_SHAPE_KEYS)
    link_key = ToJsonString(anti_ctx)
    rules.append({
        "name": "lcc_induce_cue_category_from_structure",
        "area": "cue_category_learning",
        "order": 4,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_statement", "stu"],
            ["stu", "has_local_cue_source", "u"],
            ["agent", "has_local_cue_statement", "stk"],
            ["stk", "has_local_cue_source", "k"],
            ["agent", "holds_learned_instruction_construction", "b"],
            ["agent", "has_cue_role_category", "role"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("stu"), "status"), L("observed")),
            Eq(A(V("stk"), "status"), L("observed")),
            Eq(A(V("stu"), "session_id"), A(V("stk"), "session_id")),
            Eq(A(V("u"), "surface_lower"), A(V("k"), "surface_lower")),
            Eq(A(V("u"), "claim_content_lower"),
               A(V("k"), "claim_content_lower")),
            Eq(A(V("u"), "cue_polarity"), L("positive")),
            Eq(A(V("k"), "cue_polarity"), L("positive")),
            Eq(A(V("u"), "cue_modality_surface"), L("")),
            Eq(A(V("k"), "cue_modality_surface"), L("")),
            Eq(A(V("u"), "cue_qualifier_surface"), L("")),
            Eq(A(V("k"), "cue_qualifier_surface"), L("")),
            Not(Eq(A(V("stu"), "message_id"), A(V("stk"), "message_id"))),
            Not(Eq(A(V("u"), "cue_surface_lower"),
                   A(V("k"), "cue_surface_lower"))),
            Eq(A(V("b"), "status"), L("adopted")),
            Or(Eq(A(V("b"), "operation"), L(ROLE_OPERATION)),
               Eq(A(V("b"), "operation"), L(OPERATION))),
            Eq(A(V("b"), "binding_cue_surface"),
               A(V("k"), "cue_surface_lower")),
            Eq(A(V("b"), "relation_role"), A(V("role"), "relation_role")),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"),
                       "u_bound", And(
                           Eq(A(V("u_bound"), "status"), L("adopted")),
                           Or(Eq(A(V("u_bound"), "operation"), L(OPERATION)),
                              Eq(A(V("u_bound"), "operation"),
                                 L(ROLE_OPERATION))),
                           Eq(A(V("u_bound"), "binding_cue_surface"),
                              A(V("u"), "cue_surface_lower")),
                       ))),
            Not(Exists(NodesOfType(SOURCE_TYPE), "k_conflict", And(
                Eq(A(V("k_conflict"), "session_id"),
                   A(V("stu"), "session_id")),
                Eq(A(V("k_conflict"), "surface_lower"),
                   A(V("u"), "surface_lower")),
                Eq(A(V("k_conflict"), "claim_content_lower"),
                   A(V("u"), "claim_content_lower")),
                Eq(A(V("k_conflict"), "cue_polarity"), L("positive")),
                Eq(A(V("k_conflict"), "cue_modality_surface"), L("")),
                Eq(A(V("k_conflict"), "cue_qualifier_surface"), L("")),
                Not(Eq(A(V("k_conflict"), "cue_surface_lower"),
                       A(V("u"), "cue_surface_lower"))),
                Exists(NodesOfType("LearnedInstructionConstruction"),
                       "b_conflict", And(
                           Eq(A(V("b_conflict"), "status"), L("adopted")),
                           Or(Eq(A(V("b_conflict"), "operation"),
                                 L(ROLE_OPERATION)),
                              Eq(A(V("b_conflict"), "operation"),
                                 L(OPERATION))),
                           Eq(A(V("b_conflict"), "binding_cue_surface"),
                              A(V("k_conflict"), "cue_surface_lower")),
                           Not(Eq(A(V("b_conflict"), "relation_role"),
                                  A(V("role"), "relation_role"))),
                       )),
            ))),
            Not(Exists(NodesOfType(LINK_TYPE), "prior_link", And(
                Eq(A(V("prior_link"), "message_id"),
                   A(V("stu"), "message_id")),
                Eq(A(V("prior_link"), "session_id"),
                   A(V("stu"), "session_id")),
                Eq(A(V("prior_link"), "source_rank"),
                   A(V("u"), "source_rank")),
                Eq(A(V("prior_link"), "cue_surface_lower"),
                   A(V("u"), "cue_surface_lower")),
                Eq(A(V("prior_link"), "claim_content_lower"),
                   A(V("u"), "claim_content_lower")),
            ))),
        ),
        "effects": [
            ["add_node", "link", LINK_TYPE, {
                "status": "derived",
                "provenance": "observed_structure",
                "binding_kind": "attribution_cue_category_context",
                "relation_role": term(A(V("role"), "relation_role")),
                "relation_role_name": term(A(V("role"), "name")),
                "proposition_predicate": term(
                    A(V("role"), "proposition_predicate")),
                "commitment": term(A(V("role"), "commitment")),
                "outcome_kind": term(A(V("role"), "outcome_kind")),
                "binding_cue_surface": term(
                    A(V("u"), "cue_surface_lower")),
                "cue_surface_lower": term(
                    A(V("u"), "cue_surface_lower")),
                "source_surface": term(A(V("u"), "surface")),
                "source_surface_lower": term(
                    A(V("u"), "surface_lower")),
                "claim_content_lower": term(
                    A(V("u"), "claim_content_lower")),
                "session_id": term(A(V("stu"), "session_id")),
                "message_id": term(A(V("stu"), "message_id")),
                "source_rank": term(A(V("u"), "source_rank")),
                "scope_depth": term(A(V("u"), "scope_depth")),
                "cue_polarity": term(A(V("u"), "cue_polarity")),
                "cue_modality_surface": term(
                    A(V("u"), "cue_modality_surface")),
                "cue_qualifier_surface": term(
                    A(V("u"), "cue_qualifier_surface")),
                "claim_polarity": term(A(V("u"), "claim_polarity")),
                "known_cue_surface": term(
                    A(V("k"), "cue_surface_lower")),
                "known_relation_role": term(
                    A(V("b"), "relation_role")),
                "known_message_id": term(
                    A(V("stk"), "message_id")),
                "template_json": term(ToJsonString(anti_ctx)),
                "witness_json": term(ToJsonString(witness_ctx)),
                "lesson_key": term(link_key),
            }],
            ["add_edge", "agent", "has_local_cue_link", "link", {}],
            ["add_edge", "link", "about_source", "u", {}],
            ["add_edge", "link", "from_statement", "stu", {}],
            ["add_edge", "link", "derived_from_known_source", "k", {}],
            ["add_edge", "link", "derived_from_known_statement", "stk", {}],
            ["add_edge", "link", "derived_from_binding", "b", {}],
            ["add_edge", "link", "realizes_category", "role", {}],
        ],
        "batch": False,
    })

    prop_dedup = And(
        Eq(A(V("prior_prop"), "source_message_id"),
           A(V("st"), "message_id")),
        Eq(A(V("prior_prop"), "relation_role"),
           A(V("role"), "relation_role")),
        Eq(A(V("prior_prop"), "holder"), A(V("src"), "surface")),
        Eq(A(V("prior_prop"), "session_id"), A(V("st"), "session_id")),
        Eq(A(V("prior_prop"), "provenance"),
           L("local_cue_category_binding")),
    )
    # 5. Materialize plain positive proposition from contextual structure link.
    rules.append({
        "name": "lcc_materialize_proposition_from_structure_link",
        "area": "cue_category_learning",
        "order": 7,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_link", "link"],
            ["link", "about_source", "src"],
            ["link", "from_statement", "st"],
            ["st", "from_message", "msg"],
            ["link", "realizes_category", "role"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("link"), "status"), L("derived")),
            Eq(A(V("src"), "cue_polarity"), L("positive")),
            Eq(A(V("src"), "cue_modality_surface"), L("")),
            Eq(A(V("src"), "cue_qualifier_surface"), L("")),
            Not(Exists(NodesOfType("Proposition"), "prior_prop",
                       prop_dedup)),
        ),
        "effects": [
            ["add_node", "prop", "Proposition", {
                "predicate": term(A(V("role"), "proposition_predicate")),
                "relation_role": term(A(V("role"), "relation_role")),
                "holder": term(A(V("src"), "surface")),
                "content_surface": term(
                    A(V("st"), "claim_content_surface")),
                "claim_content_lower": term(
                    A(V("st"), "claim_content_lower")),
                "source_message_id": term(A(V("st"), "message_id")),
                "session_id": term(A(V("st"), "session_id")),
                "epistemic_status": "attributed_not_verified",
                "frame_kind": "cue_category_context_binding",
                "provenance": "local_cue_category_binding",
                "binding_basis": "observed_structure",
                "source_surface": term(A(V("src"), "surface")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_surface": term(A(V("src"), "cue_surface_lower")),
                "cue_polarity": term(A(V("src"), "cue_polarity")),
                "cue_modality_surface": term(
                    A(V("src"), "cue_modality_surface")),
                "cue_qualifier_surface": term(
                    A(V("src"), "cue_qualifier_surface")),
                "claim_polarity": term(A(V("src"), "claim_polarity")),
                "commitment": term(A(V("role"), "commitment")),
                "binding_lesson_key": term(A(V("link"), "lesson_key")),
            }],
            ["add_edge", "agent", "has_relation_proposition", "prop", {}],
            ["add_edge", "prop", "from_statement", "st", {}],
            ["add_edge", "prop", "supported_by_source_message", "msg", {}],
            ["add_edge", "prop", "produced_by_structure_link", "link", {}],
            ["add_edge", "prop", "materialized_as_category", "role", {}],
        ],
        "batch": False,
    })

    # 6a. Materialize plain positive proposition from adopted outcome binding.
    rules.append({
        "name": "lcc_materialize_proposition_from_outcome_binding",
        "area": "cue_category_learning",
        "order": 7,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "holds_learned_instruction_construction", "binding"],
            ["agent", "has_cue_role_category", "role"],
            ["agent", "has_local_cue_statement", "st"],
            ["st", "has_local_cue_source", "src"],
            ["st", "from_message", "msg"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("binding"), "status"), L("adopted")),
            Eq(A(V("binding"), "operation"), L(OPERATION)),
            Eq(A(V("role"), "relation_role"),
               A(V("binding"), "relation_role")),
            Eq(A(V("binding"), "binding_cue_surface"),
               A(V("src"), "cue_surface_lower")),
            Eq(A(V("st"), "status"), L("observed")),
            Eq(A(V("src"), "cue_polarity"), L("positive")),
            Eq(A(V("src"), "cue_modality_surface"), L("")),
            Eq(A(V("src"), "cue_qualifier_surface"), L("")),
            Not(Exists(NodesOfType("Proposition"), "prior_prop",
                       prop_dedup)),
        ),
        "effects": [
            ["add_node", "prop", "Proposition", {
                "predicate": term(A(V("role"), "proposition_predicate")),
                "relation_role": term(A(V("role"), "relation_role")),
                "holder": term(A(V("src"), "surface")),
                "content_surface": term(
                    A(V("st"), "claim_content_surface")),
                "claim_content_lower": term(
                    A(V("st"), "claim_content_lower")),
                "source_message_id": term(A(V("st"), "message_id")),
                "session_id": term(A(V("st"), "session_id")),
                "epistemic_status": "attributed_not_verified",
                "frame_kind": "cue_category_outcome_binding",
                "provenance": "local_cue_category_binding",
                "binding_basis": "observed_outcome",
                "source_surface": term(A(V("src"), "surface")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_surface": term(A(V("src"), "cue_surface_lower")),
                "cue_polarity": term(A(V("src"), "cue_polarity")),
                "cue_modality_surface": term(
                    A(V("src"), "cue_modality_surface")),
                "cue_qualifier_surface": term(
                    A(V("src"), "cue_qualifier_surface")),
                "claim_polarity": term(A(V("src"), "claim_polarity")),
                "commitment": term(A(V("role"), "commitment")),
                "binding_lesson_key": term(
                    A(V("binding"), "lesson_key")),
            }],
            ["add_edge", "agent", "has_relation_proposition", "prop", {}],
            ["add_edge", "prop", "from_statement", "st", {}],
            ["add_edge", "prop", "supported_by_source_message", "msg", {}],
            ["add_edge", "prop", "produced_by_binding", "binding", {}],
            ["add_edge", "prop", "materialized_as_category", "role", {}],
        ],
        "batch": False,
    })

    # 6b. Preserve negated/modal/qualified cue attributions as qualified
    # evidence (never a categorical attribution).
    rules.append({
        "name": "lcc_materialize_qualified_proposition_from_binding",
        "area": "cue_category_learning",
        "order": 7,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "holds_learned_instruction_construction", "binding"],
            ["agent", "has_cue_role_category", "role"],
            ["agent", "has_local_cue_statement", "st"],
            ["st", "has_local_cue_source", "src"],
            ["st", "from_message", "msg"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("binding"), "status"), L("adopted")),
            Eq(A(V("binding"), "operation"), L(OPERATION)),
            Eq(A(V("role"), "relation_role"),
               A(V("binding"), "relation_role")),
            Eq(A(V("binding"), "binding_cue_surface"),
               A(V("src"), "cue_surface_lower")),
            Eq(A(V("st"), "status"), L("observed")),
            Or(Eq(A(V("src"), "cue_polarity"), L("negative")),
               Not(Eq(A(V("src"), "cue_modality_surface"), L(""))),
               Not(Eq(A(V("src"), "cue_qualifier_surface"), L("")))),
            Not(Exists(NodesOfType("Proposition"), "prior_prop",
                       prop_dedup)),
        ),
        "effects": [
            ["add_node", "prop", "Proposition", {
                "predicate": term(A(V("role"), "proposition_predicate")),
                "relation_role": term(A(V("role"), "relation_role")),
                "holder": term(A(V("src"), "surface")),
                "content_surface": term(
                    A(V("st"), "claim_content_surface")),
                "claim_content_lower": term(
                    A(V("st"), "claim_content_lower")),
                "source_message_id": term(A(V("st"), "message_id")),
                "session_id": term(A(V("st"), "session_id")),
                "epistemic_status": "attributed_qualified_unverified",
                "frame_kind": "cue_category_qualified_binding",
                "provenance": "local_cue_category_binding",
                "binding_basis": "observed_outcome",
                "source_surface": term(A(V("src"), "surface")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_surface": term(A(V("src"), "cue_surface_lower")),
                "cue_polarity": term(A(V("src"), "cue_polarity")),
                "cue_negation_surface": term(
                    A(V("src"), "cue_negation_surface")),
                "cue_modality_surface": term(
                    A(V("src"), "cue_modality_surface")),
                "cue_qualifier_surface": term(
                    A(V("src"), "cue_qualifier_surface")),
                "claim_polarity": term(A(V("src"), "claim_polarity")),
                "claim_negation_surface": term(
                    A(V("src"), "claim_negation_surface")),
                "commitment": term(A(V("role"), "commitment")),
                "binding_lesson_key": term(
                    A(V("binding"), "lesson_key")),
            }],
            ["add_edge", "agent", "has_relation_proposition", "prop", {}],
            ["add_edge", "prop", "from_statement", "st", {}],
            ["add_edge", "prop", "supported_by_source_message", "msg", {}],
            ["add_edge", "prop", "produced_by_binding", "binding", {}],
            ["add_edge", "prop", "materialized_as_category", "role", {}],
        ],
        "batch": False,
    })

    matching_props = Count(Filter(
        NodesOfType("Proposition"), "p2", And(
            Eq(A(V("p2"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("p2"), "epistemic_status"),
               L("attributed_not_verified")),
            Eq(A(V("p2"), "session_id"), A(V("q"), "session_id")),
            Eq(A(V("p2"), "provenance"),
               L("local_cue_category_binding")),
            Exists(Neighbours(V("p2"), "from_statement"), "st2", Exists(
                Neighbours(V("st2"), "has_relation_token"), "t2",
                Eq(A(V("t2"), "surface_lower"),
                   A(V("qtok"), "surface_lower")))),
        ),
    ))
    qualified_props = Count(Filter(
        NodesOfType("Proposition"), "p3", And(
            Eq(A(V("p3"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("p3"), "epistemic_status"),
               L("attributed_qualified_unverified")),
            Eq(A(V("p3"), "session_id"), A(V("q"), "session_id")),
            Eq(A(V("p3"), "provenance"),
               L("local_cue_category_binding")),
            Exists(Neighbours(V("p3"), "from_statement"), "st3", Exists(
                Neighbours(V("st3"), "has_relation_token"), "t3",
                Eq(A(V("t3"), "surface_lower"),
                   A(V("qtok"), "surface_lower")))),
        ),
    ))
    plain_props = matching_props

    # 7. Session-scoped graph-native answer with linked proposition provenance.
    rules.append({
        "name": "lcc_answer_cue_role_query",
        "area": "cue_category_learning",
        "order": 8,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_query", "q"],
            ["q", "from_message", "qm"],
            ["q", "has_relation_token", "rtok"],
            ["agent", "has_cue_role_category", "role"],
            ["q", "has_relation_token", "qtok"],
            ["agent", "has_relation_proposition", "prop"],
            ["prop", "from_statement", "st"],
            ["st", "has_relation_token", "ptok"],
        ],
        "where": And(
            Eq(A(V("rtok"), "surface_lower"),
               A(V("role"), "match_surface")),
            Eq(A(V("qtok"), "surface_lower"),
               A(V("ptok"), "surface_lower")),
            Not(Eq(A(V("qtok"), "surface_lower"),
                   A(V("role"), "match_surface"))),
            Eq(A(V("prop"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("prop"), "epistemic_status"),
               L("attributed_not_verified")),
            Eq(A(V("prop"), "provenance"),
               L("local_cue_category_binding")),
            Eq(A(V("prop"), "session_id"), A(V("q"), "session_id")),
            Not(Exists(NodesOfType("Message"), "prior_reply", And(
                Eq(A(V("prior_reply"), "relation_query_for_message_id"),
                   A(V("q"), "message_id")),
                Eq(A(V("prior_reply"), "from"), L("agent")),
            ))),
            Eq(matching_props, L(1)),
        ),
        "effects": [
            ["add_node_if_absent", "reply", "Message", {
                "from": "agent",
                "kind": "cue_role_answer",
                "relation_query_for_message_id": term(
                    A(V("q"), "message_id")),
                "text": term(StringConcat([
                    A(V("prop"), "holder"),
                    L(" is the "),
                    A(V("role"), "name"),
                    L(" for that claim."),
                ])),
            }],
            ["add_edge", "reply", "responds_to", "qm", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["add_edge", "reply", "answers_proposition", "prop", {}],
            ["set_attr", "q", "relation_query_answered", 1.0],
            ["set_attr", "q", "relation_query_answer_role",
             term(A(V("prop"), "relation_role"))],
            ["set_attr", "q", "relation_query_answer_surface",
             term(A(V("prop"), "holder"))],
        ],
        "batch": False,
    })

    # 8. Competing matching sources clarify, never silently pick one.
    rules.append({
        "name": "lcc_clarify_ambiguous_cue_query",
        "area": "cue_category_learning",
        "order": 8,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_query", "q"],
            ["q", "from_message", "qm"],
            ["q", "has_relation_token", "rtok"],
            ["agent", "has_cue_role_category", "role"],
            ["q", "has_relation_token", "qtok"],
        ],
        "where": And(
            Eq(A(V("rtok"), "surface_lower"),
               A(V("role"), "match_surface")),
            Not(Eq(A(V("qtok"), "surface_lower"),
                   A(V("role"), "match_surface"))),
            Gt(matching_props, L(1)),
            Not(Exists(NodesOfType("Message"), "prior_reply", And(
                Eq(A(V("prior_reply"), "relation_query_for_message_id"),
                   A(V("q"), "message_id")),
                Eq(A(V("prior_reply"), "from"), L("agent")),
            ))),
        ),
        "effects": [
            ["add_node_if_absent", "reply", "Message", {
                "from": "agent",
                "kind": "cue_role_clarification",
                "relation_query_for_message_id": term(
                    A(V("q"), "message_id")),
                "text": term(StringConcat([
                    L("Multiple "),
                    A(V("role"), "name"),
                    L(" attributions match that topic; which one do you mean?"),
                ])),
            }],
            ["add_edge", "reply", "responds_to", "qm", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["set_attr", "q", "relation_query_ambiguous", 1.0],
        ],
        "batch": False,
    })

    # 9. Qualified/negated/modal/uncertain attributions never answer
    # categorically; release a qualified clarification preserving the result.
    rules.append({
        "name": "lcc_clarify_qualified_cue_query",
        "area": "cue_category_learning",
        "order": 8,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_query", "q"],
            ["q", "from_message", "qm"],
            ["q", "has_relation_token", "rtok"],
            ["agent", "has_cue_role_category", "role"],
            ["q", "has_relation_token", "qtok"],
        ],
        "where": And(
            Eq(A(V("rtok"), "surface_lower"),
               A(V("role"), "match_surface")),
            Not(Eq(A(V("qtok"), "surface_lower"),
                   A(V("role"), "match_surface"))),
            Gt(qualified_props, L(0)),
            Eq(plain_props, L(0)),
            Not(Exists(NodesOfType("Message"), "prior_reply", And(
                Eq(A(V("prior_reply"), "relation_query_for_message_id"),
                   A(V("q"), "message_id")),
                Eq(A(V("prior_reply"), "from"), L("agent")),
            ))),
        ),
        "effects": [
            ["add_node_if_absent", "reply", "Message", {
                "from": "agent",
                "kind": "cue_qualified_clarification",
                "relation_query_for_message_id": term(
                    A(V("q"), "message_id")),
                "text": term(StringConcat([
                    L("The "),
                    A(V("role"), "name"),
                    L(" attribution for that claim is qualified by "
                      "negation, modality or uncertainty; I cannot "
                      "confirm it."),
                ])),
            }],
            ["add_edge", "reply", "responds_to", "qm", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["set_attr", "q", "cue_query_qualified", 1.0],
        ],
        "batch": False,
    })

    production_specs = [
        ("Agent", "has_local_cue_policy", POLICY_TYPE),
        ("Agent", "has_cue_role_category", ROLE_TYPE),
        ("Agent", "has_local_cue_statement", STATEMENT_TYPE),
        ("Agent", "has_local_cue_query", QUERY_TYPE),
        ("Agent", "has_local_cue_gap", GAP_TYPE),
        ("Agent", "has_local_cue_outcome", OUTCOME_TYPE),
        ("Agent", "has_local_cue_observed_role", OBSERVED_TYPE),
        ("Agent", "has_local_cue_proposal", PROPOSAL_TYPE),
        ("Agent", "has_local_cue_lesson", "LessonCandidate"),
        ("Agent", "has_local_cue_link", LINK_TYPE),
        ("Agent", "holds_learned_instruction_construction",
         "LearnedInstructionConstruction"),
        ("Agent", "has_relation_proposition", "Proposition"),
        ("Agent", "sent", "Message"),
        (STATEMENT_TYPE, "from_message", "Message"),
        (STATEMENT_TYPE, "from_event", "EpisodicEvent"),
        (STATEMENT_TYPE, "has_local_cue_source", SOURCE_TYPE),
        (STATEMENT_TYPE, "has_relation_token", TOKEN_TYPE),
        (SOURCE_TYPE, "has_attribution_cue", CUE_TYPE),
        (SOURCE_TYPE, "scopes_over", SOURCE_TYPE),
        (QUERY_TYPE, "from_message", "Message"),
        (QUERY_TYPE, "from_event", "EpisodicEvent"),
        (QUERY_TYPE, "has_relation_token", TOKEN_TYPE),
        (GAP_TYPE, "from_statement", STATEMENT_TYPE),
        (GAP_TYPE, "about_source", SOURCE_TYPE),
        (OBSERVED_TYPE, "from_outcome", OUTCOME_TYPE),
        (OBSERVED_TYPE, "from_statement", STATEMENT_TYPE),
        (OBSERVED_TYPE, "from_source", SOURCE_TYPE),
        (OBSERVED_TYPE, "observed_category", ROLE_TYPE),
        (PROPOSAL_TYPE, "derived_from_first_observation", OBSERVED_TYPE),
        (PROPOSAL_TYPE, "derived_from_second_observation", OBSERVED_TYPE),
        (PROPOSAL_TYPE, "from_outcome_first", OUTCOME_TYPE),
        (PROPOSAL_TYPE, "from_outcome_second", OUTCOME_TYPE),
        (PROPOSAL_TYPE, "realizes_as", "LearnedInstructionConstruction"),
        (PROPOSAL_TYPE, "has_independent_witness",
         "IndependentConstructionReplayWitness"),
        ("LessonCandidate", "tests_construction_proposal", PROPOSAL_TYPE),
        ("LessonCandidate", "grounded_in_observation_first", OBSERVED_TYPE),
        ("LessonCandidate", "grounded_in_observation_second", OBSERVED_TYPE),
        ("LessonCandidate", "has_construction_witness",
         "IndependentConstructionReplayWitness"),
        ("LessonCandidate", "validated_by", "LessonReplay"),
        ("LearnedInstructionConstruction", "derived_from", "LessonCandidate"),
        (LINK_TYPE, "about_source", SOURCE_TYPE),
        (LINK_TYPE, "from_statement", STATEMENT_TYPE),
        (LINK_TYPE, "derived_from_known_source", SOURCE_TYPE),
        (LINK_TYPE, "derived_from_known_statement", STATEMENT_TYPE),
        (LINK_TYPE, "derived_from_binding",
         "LearnedInstructionConstruction"),
        (LINK_TYPE, "realizes_category", ROLE_TYPE),
        ("Proposition", "from_statement", STATEMENT_TYPE),
        ("Proposition", "supported_by_source_message", "Message"),
        ("Proposition", "produced_by_binding",
         "LearnedInstructionConstruction"),
        ("Proposition", "produced_by_structure_link", LINK_TYPE),
        ("Proposition", "materialized_as_category", ROLE_TYPE),
        ("Message", "responds_to", "Message"),
        ("Message", "answers_proposition", "Proposition"),
    ]
    productions = []
    for index, (src, edge, tgt) in enumerate(production_specs):
        productions.append({
            "provenance": f"local_cue_category_learning:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "local_cue_category_learning",
        "version": "1.0.0",
        "depends_on": [
            "episodic_working_memory_core",
            "conversation_self_concern",
            "local_lesson_learning",
            "local_role_learning",
        ],
        "area": "learning",
        "description": (
            "Opt-in teacher-free local cue-category acquisition. The adapter "
            "mechanically projects parsed attribution sources and independent "
            "observable outcome events; native rules mint gaps, induce "
            "cue-category bindings from independent outcome observations with "
            "AntiUnify/AntiUnifyWitness, independently replay and adopt them, "
            "derive contextual category links for unseen cues from observed "
            "relational structure, materialize polarity/modality/scope/"
            "commitment-preserving Proposition evidence, and release "
            "session-scoped answers or qualified/ambiguous clarifications. No "
            "teacher request, lexical role list or expected answer is "
            "embedded."),
        "microtheory": {
            "name": "local_cue_category_learning",
            "description": (
                "Attribution cue categories are acquired from independent "
                "observable outcomes, or identified for unseen cues from "
                "observed relational context, and materialized as attributed "
                "propositions with preserved qualifiers."),
        },
        "nodes": [policy, reporter, holder],
        "edges": [
            {"src": {"role": "agent_root"},
             "type": "has_local_cue_policy", "tgt": {"local": 1},
             "attrs": {}},
            {"src": {"role": "agent_root"},
             "type": "has_cue_role_category", "tgt": {"local": 2},
             "attrs": {}},
            {"src": {"role": "agent_root"},
             "type": "has_cue_role_category", "tgt": {"local": 3},
             "attrs": {}},
        ],
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/local_cue_category_learning.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
