#!/usr/bin/env python3
"""Authoring helper emitting seeds/local_role_learning.json.

Graph data only: no agent runs here. The emitted seed declares generic local
role gap, correction, cue/scope and position hypothesis proposals, independent
replay verdicts, adoption, Proposition materialization and session-scoped query
rules, plus Gamma productions. Cases, answers and expected labels are not part
of this seed.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OPERATION = "bind_attribution_source_role_by_cue_scope_shape"
POLICY_TYPE = "LocalRoleLearningPolicy"
STATEMENT_TYPE = "LocalRoleStatement"
QUERY_TYPE = "LocalRoleQuery"
SOURCE_TYPE = "LocalAttributionSource"
CUE_TYPE = "LocalAttributionCue"
TOKEN_TYPE = "LocalRoleToken"
GAP_TYPE = "LocalRoleGap"
CORRECTION_TYPE = "LocalRoleCorrection"
PROPOSAL_TYPE = "LocalRoleBindingProposal"
ROLE_TYPE = "AttributionRole"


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


def AntiUnify(v1, v2):
    return {"type": "AntiUnify", "values": Vec([shape(v1), shape(v2)]),
            "wild": "·?·"}


def AntiUnifyWitness(v1, v2):
    return {"type": "AntiUnifyWitness", "values": Vec([shape(v1), shape(v2)]),
            "wild": "·?·"}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


SHAPE_KEYS = ("role", "pos", "source_rank", "scope_depth", "cue_role",
              "cue_pos", "cue_surface", "surface")


def shape(var_name):
    pairs = []
    for key in SHAPE_KEYS:
        pairs.extend([L(key), A(V(var_name), key)])
    return MkDict(pairs)


def term(value):
    return {"__term__": value}


def _proposal_rule(name, *, hypothesis_kind, where_extra):
    anti = AntiUnify("a", "b")
    witness = AntiUnifyWitness("a", "b")
    lesson_key = ToJsonString(anti)
    proposal_attrs = {
        "status": "frozen_for_replay",
        "provenance": "local_role_observation",
        "binding_kind": "attribution_source_role",
        "hypothesis_kind": hypothesis_kind,
        "relation_role": term(A(V("a"), "relation_role")),
        "relation_role_name": term(A(V("a"), "relation_role_name")),
        "binding_role": term(DictGet(anti, "role")),
        "binding_pos": term(DictGet(anti, "pos")),
        "binding_source_rank": term(DictGet(anti, "source_rank")),
        "binding_scope_depth": term(DictGet(anti, "scope_depth")),
        "binding_cue_role": term(DictGet(anti, "cue_role")),
        "binding_cue_pos": term(DictGet(anti, "cue_pos")),
        "binding_cue_surface": term(DictGet(anti, "cue_surface")),
        "template_json": term(ToJsonString(anti)),
        "witness_json": term(ToJsonString(witness)),
        "lesson_key": term(lesson_key),
    }
    lesson_attrs = {
        "status": "staged",
        "lesson_kind": "local_role_binding",
        "provenance": "local_role_observation",
        "hypothesis_kind": hypothesis_kind,
        "relation_role": term(A(V("a"), "relation_role")),
        "binding_role": term(DictGet(anti, "role")),
        "binding_pos": term(DictGet(anti, "pos")),
        "binding_source_rank": term(DictGet(anti, "source_rank")),
        "binding_scope_depth": term(DictGet(anti, "scope_depth")),
        "binding_cue_role": term(DictGet(anti, "cue_role")),
        "binding_cue_pos": term(DictGet(anti, "cue_pos")),
        "binding_cue_surface": term(DictGet(anti, "cue_surface")),
        "lesson_key": term(lesson_key),
        "replay_required": 1,
        "alignment_status": "pending_replay",
    }
    return {
        "name": name,
        "area": "role_learning",
        "order": 4,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_policy", "pol"],
            ["agent", "has_local_role_correction", "a"],
            ["agent", "has_local_role_correction", "b"],
            ["a", "about_statement", "obs_a"],
            ["b", "about_statement", "obs_b"],
            ["obs_a", "from_event", "ev_a"],
            ["obs_b", "from_event", "ev_b"],
            ["agent", "recorded_working_memory_episode", "ep_a"],
            ["ep_a", "bound_event", "ev_a"],
            ["agent", "recorded_working_memory_episode", "ep_b"],
            ["ep_b", "bound_event", "ev_b"],
        ],
        "where": And(
            Eq(A(V("pol"), "enabled"), L(1.0)),
            Eq(A(V("pol"), "observe"), L(1.0)),
            Eq(A(V("a"), "status"), L("observed")),
            Eq(A(V("b"), "status"), L("observed")),
            Eq(A(V("a"), "relation_role"), A(V("b"), "relation_role")),
            Not(Eq(A(V("a"), "surface_lower"),
                   A(V("b"), "surface_lower"))),
            Not(Eq(A(V("a"), "correction_message_id"),
                   A(V("b"), "correction_message_id"))),
            Gt(A(V("a"), "correction_message_id"),
               A(V("b"), "correction_message_id")),
            Gt(A(V("ep_a"), "replay_count"), L(0.0)),
            Gt(A(V("ep_b"), "replay_count"), L(0.0)),
            where_extra,
            Not(Exists(NodesOfType(PROPOSAL_TYPE), "prior_prop", And(
                Eq(A(V("prior_prop"), "relation_role"),
                   A(V("a"), "relation_role")),
                Eq(A(V("prior_prop"), "lesson_key"), lesson_key),
            ))),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"),
                       "prior_b", And(
                           Eq(A(V("prior_b"), "operation"), L(OPERATION)),
                           Eq(A(V("prior_b"), "lesson_key"), lesson_key),
                       ))),
        ),
        "effects": [
            ["add_node", "proposal", PROPOSAL_TYPE, proposal_attrs],
            ["add_edge", "agent", "has_local_role_proposal", "proposal", {}],
            ["add_edge", "proposal", "derived_from_correction", "a", {}],
            ["add_edge", "proposal", "derived_from_correction", "b", {}],
            ["add_node", "lesson", "LessonCandidate", lesson_attrs],
            ["add_edge", "lesson", "tests_construction_proposal",
             "proposal", {}],
            ["add_edge", "lesson", "grounded_in_correction", "a", {}],
            ["add_edge", "lesson", "grounded_in_correction", "b", {}],
        ],
        "batch": False,
    }


def build():
    policy = {
        "local_id": 1, "type": POLICY_TYPE,
        "attrs": {"name": "local_role_learning_v1",
                  "enabled": 0.0, "observe": 0.0},
    }
    reporter = {
        "local_id": 2, "type": ROLE_TYPE,
        "attrs": {"name": "reporter", "match_surface": "reporter",
                  "relation_role": "reporter",
                  "proposition_predicate": "reported_speech",
                  "description": "source role that reports a claim"},
    }
    holder = {
        "local_id": 3, "type": ROLE_TYPE,
        "attrs": {"name": "holder", "match_surface": "holder",
                  "relation_role": "belief_holder",
                  "proposition_predicate": "attitude:belief",
                  "description": "source role that holds a belief"},
    }
    rules = []

    # 1. Graph-owned gap for every projected attribution source (cue + scope).
    rules.append({
        "name": "lr_role_mint_gap_for_unbound_source",
        "area": "role_learning",
        "order": 1,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_policy", "pol"],
            ["agent", "has_local_role_statement", "st"],
            ["st", "has_local_role_source", "src"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Not(Exists(NodesOfType(GAP_TYPE), "prior_gap", And(
                Eq(A(V("prior_gap"), "surface_lower"),
                   A(V("src"), "surface_lower")),
                Eq(A(V("prior_gap"), "source_rank"),
                   A(V("src"), "source_rank")),
                Eq(A(V("prior_gap"), "scope_depth"),
                   A(V("src"), "scope_depth")),
                Eq(A(V("prior_gap"), "cue_surface"),
                   A(V("src"), "cue_surface")),
                Eq(A(V("prior_gap"), "role"), A(V("src"), "role")),
                Eq(A(V("prior_gap"), "pos"), A(V("src"), "pos")),
            ))),
        ),
        "effects": [
            ["add_node", "gap", GAP_TYPE, {
                "message_id": term(A(V("st"), "message_id")),
                "surface": term(A(V("src"), "surface")),
                "surface_lower": term(A(V("src"), "surface_lower")),
                "role": term(A(V("src"), "role")),
                "pos": term(A(V("src"), "pos")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_role": term(A(V("src"), "cue_role")),
                "cue_pos": term(A(V("src"), "cue_pos")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "cue_order": term(A(V("src"), "cue_order")),
                "status": "open",
                "provenance": "graph_local_role_gap",
            }],
            ["add_edge", "agent", "has_local_role_gap", "gap", {}],
            ["add_edge", "gap", "from_statement", "st", {}],
            ["add_edge", "gap", "about_source", "src", {}],
        ],
        "batch": False,
    })

    # 2. A locally observed copula role-label statement labels a prior source.
    rules.append({
        "name": "lr_role_record_local_role_correction",
        "area": "role_learning",
        "order": 2,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_policy", "pol"],
            ["agent", "has_local_role_statement", "corr"],
            ["agent", "has_relation_role", "role"],
            ["agent", "has_local_role_gap", "gap"],
            ["gap", "from_statement", "obs"],
            ["gap", "about_source", "src"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Not(Eq(A(V("corr"), "object_surface_lower"), L(""))),
            Not(Eq(A(V("corr"), "subject_surface_lower"), L(""))),
            Eq(A(V("role"), "match_surface"),
               A(V("corr"), "object_surface_lower")),
            Eq(A(V("src"), "surface_lower"),
               A(V("corr"), "subject_surface_lower")),
            Not(Eq(A(V("obs"), "message_id"),
                   A(V("corr"), "message_id"))),
            Gt(A(V("corr"), "message_id"), A(V("obs"), "message_id")),
            Not(Exists(NodesOfType(CORRECTION_TYPE), "prior_corr", And(
                Eq(A(V("prior_corr"), "relation_role"),
                   A(V("role"), "relation_role")),
                Eq(A(V("prior_corr"), "surface_lower"),
                   A(V("src"), "surface_lower")),
                Eq(A(V("prior_corr"), "source_rank"),
                   A(V("src"), "source_rank")),
                Eq(A(V("prior_corr"), "scope_depth"),
                   A(V("src"), "scope_depth")),
                Eq(A(V("prior_corr"), "cue_surface"),
                   A(V("src"), "cue_surface")),
                Eq(A(V("prior_corr"), "source_message_id"),
                   A(V("obs"), "message_id")),
            ))),
        ),
        "effects": [
            ["add_node", "corrnode", CORRECTION_TYPE, {
                "relation_role": term(A(V("role"), "relation_role")),
                "relation_role_name": term(A(V("role"), "name")),
                "proposition_predicate": term(
                    A(V("role"), "proposition_predicate")),
                "surface": term(A(V("src"), "surface")),
                "surface_lower": term(A(V("src"), "surface_lower")),
                "role": term(A(V("src"), "role")),
                "pos": term(A(V("src"), "pos")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_role": term(A(V("src"), "cue_role")),
                "cue_pos": term(A(V("src"), "cue_pos")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "cue_order": term(A(V("src"), "cue_order")),
                "correction_message_id": term(
                    A(V("corr"), "message_id")),
                "source_message_id": term(A(V("obs"), "message_id")),
                "status": "observed",
                "provenance": "observed_local_role_correction",
            }],
            ["add_edge", "agent", "has_local_role_correction",
             "corrnode", {}],
            ["add_edge", "corrnode", "labels_source", "src", {}],
            ["add_edge", "corrnode", "from_correction_message", "corr", {}],
            ["add_edge", "corrnode", "about_statement", "obs", {}],
            ["set_attr", "src", "was_labeled_by_local_role_correction", 1.0],
        ],
        "batch": False,
    })

    # 3. A later role label for the same source statement supersedes an earlier
    # mistaken attribution label; induction reads only active corrections.
    rules.append({
        "name": "lr_role_supersede_prior_role_correction",
        "area": "role_learning",
        "order": 3,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_correction", "old"],
            ["agent", "has_local_role_correction", "new"],
        ],
        "where": And(
            Eq(A(V("old"), "status"), L("observed")),
            Eq(A(V("new"), "status"), L("observed")),
            Eq(A(V("old"), "surface_lower"), A(V("new"), "surface_lower")),
            Eq(A(V("old"), "source_message_id"),
               A(V("new"), "source_message_id")),
            Not(Eq(A(V("old"), "relation_role"),
                   A(V("new"), "relation_role"))),
            Gt(A(V("new"), "correction_message_id"),
               A(V("old"), "correction_message_id")),
        ),
        "effects": [
            ["set_attr", "old", "status", "superseded"],
            ["add_edge", "new", "supersedes", "old", {}],
        ],
        "batch": False,
    })

    # 4a. Cue/scope hypothesis: two active corrections of the same role share a
    # cue surface across contrasting positions/scopes. AntiUnify keeps what the
    # contrast agrees on (the cue) and wildcards what it varies (rank/scope).
    rules.append(_proposal_rule(
        "lr_role_propose_cue_scope_binding",
        hypothesis_kind="cue_scope_shape",
        where_extra=And(
            Eq(A(V("a"), "cue_surface"), A(V("b"), "cue_surface")),
        ),
    ))

    # 4b. Position/scope hypothesis alternative: same role corrections share a
    # source rank/scope depth but differ in cue. Retained as a hypothesis only;
    # independent replay must test it (and can reject it).
    rules.append(_proposal_rule(
        "lr_role_propose_position_scope_hypothesis",
        hypothesis_kind="position_scope_hypothesis",
        where_extra=And(
            Not(Eq(A(V("a"), "cue_surface"), A(V("b"), "cue_surface"))),
            Eq(A(V("a"), "source_rank"), A(V("b"), "source_rank")),
            Eq(A(V("a"), "scope_depth"), A(V("b"), "scope_depth")),
        ),
    ))

    # 5. Independent replay verdicts (pass only all-cases witness).
    rules.append({
        "name": "lr_role_record_role_replay_passed",
        "area": "role_learning",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": [
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "has_construction_witness", "witness"],
        ],
        "where": And(
            Eq(A(V("lesson"), "lesson_kind"), L("local_role_binding")),
            Eq(A(V("lesson"), "status"), L("staged")),
            Eq(A(V("proposal"), "status"), L("frozen_for_replay")),
            Eq(A(V("witness"), "outcome"), L("passed")),
            Eq(A(V("witness"), "passed_cases"),
               A(V("witness"), "total_cases")),
            Gt(A(V("witness"), "total_cases"), L(0)),
        ),
        "effects": [
            ["add_node", "replay", "LessonReplay", {
                "outcome": "passed",
                "validation_kind": "independent_local_role_binding",
                "evaluator_id": term(A(V("witness"), "evaluator_id")),
                "passed_cases": term(A(V("witness"), "passed_cases")),
                "total_cases": term(A(V("witness"), "total_cases")),
                "provenance": "local_role_observation",
                "relation_role": term(A(V("lesson"), "relation_role")),
                "hypothesis_kind": term(A(V("lesson"), "hypothesis_kind")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "lesson", "validated_by", "replay", {}],
            ["set_attr", "lesson", "status", "replayed_passed"],
            ["set_attr", "lesson", "alignment_status",
             "aligned_by_independent_role_replay"],
            ["set_attr", "proposal", "status", "replayed_passed"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "lr_role_record_role_replay_failed",
        "area": "role_learning",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": [
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "has_construction_witness", "witness"],
        ],
        "where": And(
            Eq(A(V("lesson"), "lesson_kind"), L("local_role_binding")),
            Eq(A(V("lesson"), "status"), L("staged")),
            Eq(A(V("proposal"), "status"), L("frozen_for_replay")),
            Or(
                Eq(A(V("witness"), "outcome"), L("failed")),
                Not(Eq(A(V("witness"), "passed_cases"),
                       A(V("witness"), "total_cases"))),
            ),
        ),
        "effects": [
            ["add_node", "replay", "LessonReplay", {
                "outcome": "failed",
                "validation_kind": "independent_local_role_binding",
                "evaluator_id": term(A(V("witness"), "evaluator_id")),
                "passed_cases": term(A(V("witness"), "passed_cases")),
                "total_cases": term(A(V("witness"), "total_cases")),
                "failure_reason": term(A(V("witness"), "failure_reason")),
                "provenance": "local_role_observation",
                "relation_role": term(A(V("lesson"), "relation_role")),
                "hypothesis_kind": term(A(V("lesson"), "hypothesis_kind")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "lesson", "validated_by", "replay", {}],
            ["set_attr", "lesson", "status", "blocked"],
            ["set_attr", "lesson", "verdict",
             "rejected_by_independent_local_role_replay"],
            ["set_attr", "proposal", "status", "rejected_by_replay"],
        ],
        "batch": False,
    })

    # 6. Adoption only after all-cases replay; multiple cue bindings per role
    # are distinct lessons keyed by their template.
    rules.append({
        "name": "lr_role_adopt_role_binding_after_replay",
        "area": "role_learning",
        "order": 6,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_policy", "pol"],
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "validated_by", "replay"],
        ],
        "where": And(
            Eq(A(V("lesson"), "lesson_kind"), L("local_role_binding")),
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
                "name": "local attribution role binding",
                "hypothesis_kind": term(
                    A(V("proposal"), "hypothesis_kind")),
                "relation_role": term(A(V("proposal"), "relation_role")),
                "binding_role": term(A(V("proposal"), "binding_role")),
                "binding_pos": term(A(V("proposal"), "binding_pos")),
                "binding_source_rank": term(
                    A(V("proposal"), "binding_source_rank")),
                "binding_scope_depth": term(
                    A(V("proposal"), "binding_scope_depth")),
                "binding_cue_role": term(
                    A(V("proposal"), "binding_cue_role")),
                "binding_cue_pos": term(
                    A(V("proposal"), "binding_cue_pos")),
                "binding_cue_surface": term(
                    A(V("proposal"), "binding_cue_surface")),
                "template_json": term(A(V("proposal"), "template_json")),
                "witness_json": term(A(V("proposal"), "witness_json")),
                "provenance": "local_role_observation",
                "evaluator_id": term(A(V("replay"), "evaluator_id")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "agent", "holds_learned_instruction_construction",
             "construction", {}],
            ["add_edge", "proposal", "realizes_as", "construction", {}],
            ["add_edge", "construction", "derived_from", "lesson", {}],
            ["set_attr", "lesson", "status", "adopted"],
            ["set_attr", "proposal", "status", "adopted"],
        ],
        "batch": False,
    })

    # 7. Materialize Proposition evidence matching held cue/scope shape.
    pattern_keys = (
        ("role", "binding_role"),
        ("pos", "binding_pos"),
        ("source_rank", "binding_source_rank"),
        ("scope_depth", "binding_scope_depth"),
        ("cue_role", "binding_cue_role"),
        ("cue_pos", "binding_cue_pos"),
        ("cue_surface", "binding_cue_surface"),
    )
    pattern_pairs = []
    instance_pairs = []
    for key, binding_key in pattern_keys:
        pattern_pairs.extend([L(key), A(V("binding"), binding_key)])
        instance_pairs.extend([L(key), A(V("src"), key)])
    rules.append({
        "name": "lr_role_materialize_role_proposition",
        "area": "role_learning",
        "order": 7,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_relation_role", "role"],
            ["agent", "holds_learned_instruction_construction", "binding"],
            ["agent", "has_local_role_statement", "st"],
            ["st", "has_local_role_source", "src"],
            ["st", "from_message", "msg"],
        ],
        "where": And(
            Eq(A(V("binding"), "status"), L("adopted")),
            Eq(A(V("binding"), "operation"), L(OPERATION)),
            Eq(A(V("binding"), "relation_role"),
               A(V("role"), "relation_role")),
            Covers(MkDict(pattern_pairs), MkDict(instance_pairs)),
            Not(Exists(NodesOfType("Proposition"), "prior_prop", And(
                Eq(A(V("prior_prop"), "source_message_id"),
                   A(V("st"), "message_id")),
                Eq(A(V("prior_prop"), "relation_role"),
                   A(V("role"), "relation_role")),
                Eq(A(V("prior_prop"), "holder"), A(V("src"), "surface")),
                Eq(A(V("prior_prop"), "session_id"),
                   A(V("st"), "session_id")),
            ))),
        ),
        "effects": [
            ["add_node", "prop", "Proposition", {
                "predicate": term(A(V("role"), "proposition_predicate")),
                "relation_role": term(A(V("role"), "relation_role")),
                "holder": term(A(V("src"), "surface")),
                "content_surface": term(A(V("st"), "utterance")),
                "source_message_id": term(A(V("st"), "message_id")),
                "session_id": term(A(V("st"), "session_id")),
                "epistemic_status": "attributed_not_verified",
                "frame_kind": "binding_materialized_relation",
                "provenance": "local_role_binding",
                "source_surface": term(A(V("src"), "surface")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "binding_lesson_key": term(
                    A(V("binding"), "lesson_key")),
            }],
            ["add_edge", "agent", "has_relation_proposition", "prop", {}],
            ["add_edge", "prop", "produced_by_binding", "binding", {}],
            ["add_edge", "prop", "from_statement", "st", {}],
            ["add_edge", "prop", "supported_by_source_message", "msg", {}],
        ],
        "batch": False,
    })

    # 8. Session-scoped graph-native answer with linked proposition provenance.
    matching_props = Count(Filter(
        NodesOfType("Proposition"), "p2", And(
            Eq(A(V("p2"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("p2"), "epistemic_status"),
               L("attributed_not_verified")),
            Eq(A(V("p2"), "session_id"), A(V("q"), "session_id")),
            Exists(Neighbours(V("p2"), "from_statement"), "st2", Exists(
                Neighbours(V("st2"), "has_relation_token"), "t2",
                Eq(A(V("t2"), "surface_lower"),
                   A(V("qtok"), "surface_lower")))),
        ),
    ))
    rules.append({
        "name": "lr_role_answer_role_query",
        "area": "role_learning",
        "order": 8,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_query", "q"],
            ["q", "from_message", "qm"],
            ["q", "has_relation_token", "rtok"],
            ["agent", "has_relation_role", "role"],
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
                "kind": "role_answer",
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

    # 9. Competing matching sources clarify, never silently pick one.
    rules.append({
        "name": "lr_role_clarify_ambiguous_role_query",
        "area": "role_learning",
        "order": 8,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_role_query", "q"],
            ["q", "from_message", "qm"],
            ["q", "has_relation_token", "rtok"],
            ["agent", "has_relation_role", "role"],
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
                "kind": "role_clarification",
                "relation_query_for_message_id": term(
                    A(V("q"), "message_id")),
                "text": term(StringConcat([
                    L("Multiple "),
                    A(V("role"), "name"),
                    L(" claims match that topic; which one do you mean?"),
                ])),
            }],
            ["add_edge", "reply", "responds_to", "qm", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["set_attr", "q", "relation_query_ambiguous", 1.0],
        ],
        "batch": False,
    })

    production_specs = [
        ("Agent", "has_local_role_policy", POLICY_TYPE),
        ("Agent", "has_relation_role", ROLE_TYPE),
        ("Agent", "has_local_role_statement", STATEMENT_TYPE),
        ("Agent", "has_local_role_query", QUERY_TYPE),
        ("Agent", "has_local_role_gap", GAP_TYPE),
        ("Agent", "has_local_role_correction", CORRECTION_TYPE),
        ("Agent", "has_local_role_proposal", PROPOSAL_TYPE),
        ("Agent", "holds_learned_instruction_construction",
         "LearnedInstructionConstruction"),
        ("Agent", "has_relation_proposition", "Proposition"),
        ("Agent", "sent", "Message"),
        (STATEMENT_TYPE, "from_message", "Message"),
        (STATEMENT_TYPE, "from_event", "EpisodicEvent"),
        (STATEMENT_TYPE, "has_local_role_source", SOURCE_TYPE),
        (STATEMENT_TYPE, "has_relation_token", TOKEN_TYPE),
        (SOURCE_TYPE, "has_attribution_cue", CUE_TYPE),
        (SOURCE_TYPE, "scopes_over", SOURCE_TYPE),
        (QUERY_TYPE, "from_message", "Message"),
        (QUERY_TYPE, "from_event", "EpisodicEvent"),
        (QUERY_TYPE, "has_relation_token", TOKEN_TYPE),
        (GAP_TYPE, "from_statement", STATEMENT_TYPE),
        (GAP_TYPE, "about_source", SOURCE_TYPE),
        (CORRECTION_TYPE, "labels_source", SOURCE_TYPE),
        (CORRECTION_TYPE, "from_correction_message", STATEMENT_TYPE),
        (CORRECTION_TYPE, "about_statement", STATEMENT_TYPE),
        (CORRECTION_TYPE, "supersedes", CORRECTION_TYPE),
        (PROPOSAL_TYPE, "derived_from_correction", CORRECTION_TYPE),
        ("LessonCandidate", "tests_construction_proposal", PROPOSAL_TYPE),
        ("LessonCandidate", "grounded_in_correction", CORRECTION_TYPE),
        ("LessonCandidate", "validated_by", "LessonReplay"),
        ("LessonCandidate", "has_construction_witness",
         "IndependentConstructionReplayWitness"),
        (PROPOSAL_TYPE, "has_independent_witness",
         "IndependentConstructionReplayWitness"),
        (PROPOSAL_TYPE, "realizes_as", "LearnedInstructionConstruction"),
        ("LearnedInstructionConstruction", "derived_from", "LessonCandidate"),
        ("Proposition", "from_statement", STATEMENT_TYPE),
        ("Proposition", "produced_by_binding",
         "LearnedInstructionConstruction"),
        ("Proposition", "supported_by_source_message", "Message"),
        ("Message", "responds_to", "Message"),
        ("Message", "answers_proposition", "Proposition"),
    ]
    productions = []
    for index, (src, edge, tgt) in enumerate(production_specs):
        productions.append({
            "provenance": f"local_role_learning:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "local_role_learning",
        "version": "1.0.0",
        "depends_on": [
            "episodic_working_memory_core",
            "conversation_self_concern",
            "local_lesson_learning",
        ],
        "area": "learning",
        "description": (
            "Opt-in teacher-free local attribution-source role learning with "
            "cue and scope preservation. The adapter projects parsed sources, "
            "cue/scope nodes, questions and local copula role labels "
            "mechanically; native rules mint graph gaps/corrections, derive "
            "cue/scope and position hypotheses via AntiUnify/AntiUnifyWitness, "
            "independently replay alternatives with negative controls, adopt "
            "only all-case witnesses, materialize attributed_not_verified "
            "Proposition evidence and answer session-scoped role queries with "
            "linked proposition provenance. No teacher request or expected "
            "answer is embedded."),
        "microtheory": {
            "name": "local_role_learning",
            "description": (
                "Attribution source roles are acquired from contrasting local "
                "corrections, replayed with negative controls, and materialized "
                "as attributed propositions."),
        },
        "nodes": [policy, reporter, holder],
        "edges": [
            {"src": {"role": "agent_root"},
             "type": "has_local_role_policy", "tgt": {"local": 1},
             "attrs": {}},
            {"src": {"role": "agent_root"},
             "type": "has_relation_role", "tgt": {"local": 2}, "attrs": {}},
            {"src": {"role": "agent_root"},
             "type": "has_relation_role", "tgt": {"local": 3}, "attrs": {}},
        ],
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/local_role_learning.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
