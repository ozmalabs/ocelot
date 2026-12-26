#!/usr/bin/env python3
"""Authoring helper emitting seeds/local_relation_learning.json.

Graph data only: no agent runs here. The emitted seed declares the generic
local relation gap/proposal/replay/adoption rules, Γ edge productions, the
policy and relation-role ontology. Cases, answers and expected labels are not
part of this seed.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


SHAPE_KEYS = ("role", "pos", "source_rank", "cue_role", "cue_pos",
              "surface", "cue_surface")


def shape(var_name):
    pairs = []
    for key in SHAPE_KEYS:
        pairs.extend([L(key), A(V(var_name), key)])
    return MkDict(pairs)


def bind_expr(node, key):
    return {"__term__": DictGet(A(V(node), "anti_placeholder") if False else
                               AntiUnify("a", "b"), key)}


def term(value):
    return {"__term__": value}


def build():
    policy = {
        "local_id": 1, "type": "LocalRelationLearningPolicy",
        "attrs": {"name": "local_relation_learning_v1",
                  "enabled": 0.0, "observe": 0.0},
    }
    reporter = {
        "local_id": 2, "type": "RelationRole",
        "attrs": {"name": "reporter", "match_surface": "reporter",
                  "relation_role": "reporter",
                  "proposition_predicate": "reported_speech",
                  "description": "source role that reports a claim"},
    }
    holder = {
        "local_id": 3, "type": "RelationRole",
        "attrs": {"name": "holder", "match_surface": "holder",
                  "relation_role": "belief_holder",
                  "proposition_predicate": "attitude:belief",
                  "description": "source role that holds a belief"},
    }
    rules = []

    # 1. Graph-owned gap for every projected attribution source.
    rules.append({
        "name": "lr_mint_gap_for_unbound_source",
        "area": "relation_learning",
        "order": 1,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_relation_policy", "pol"],
            ["agent", "has_local_relation_statement", "st"],
            ["st", "has_local_relation_source", "src"],
        ],
        "where": And(
            Eq(A(V("pol"), "observe"), L(1.0)),
            Not(Exists(NodesOfType("LocalRelationGap"), "prior_gap", And(
                Eq(A(V("prior_gap"), "source_rank"), A(V("src"), "source_rank")),
                Eq(A(V("prior_gap"), "surface_lower"), A(V("src"), "surface_lower")),
                Eq(A(V("prior_gap"), "cue_surface"), A(V("src"), "cue_surface")),
                Eq(A(V("prior_gap"), "role"), A(V("src"), "role")),
                Eq(A(V("prior_gap"), "pos"), A(V("src"), "pos")),
            ))),
        ),
        "effects": [
            ["add_node", "gap", "LocalRelationGap", {
                "message_id": term(A(V("st"), "message_id")),
                "surface": term(A(V("src"), "surface")),
                "surface_lower": term(A(V("src"), "surface_lower")),
                "role": term(A(V("src"), "role")),
                "pos": term(A(V("src"), "pos")),
                "source_rank": term(A(V("src"), "source_rank")),
                "cue_role": term(A(V("src"), "cue_role")),
                "cue_pos": term(A(V("src"), "cue_pos")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "status": "open",
                "provenance": "graph_local_relation_gap",
            }],
            ["add_edge", "agent", "has_local_relation_gap", "gap", {}],
            ["add_edge", "gap", "from_statement", "st", {}],
            ["add_edge", "gap", "about_source", "src", {}],
        ],
        "batch": False,
    })

    # 2. A locally observed role-label statement labels a prior source.
    rules.append({
        "name": "lr_record_local_role_correction",
        "area": "relation_learning",
        "order": 2,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_relation_policy", "pol"],
            ["agent", "has_local_relation_statement", "corr"],
            ["agent", "has_relation_role", "role"],
            ["agent", "has_local_relation_gap", "gap"],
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
            Not(Eq(A(V("obs"), "message_id"), A(V("corr"), "message_id"))),
            Not(Exists(NodesOfType("LocalRelationCorrection"), "prior_corr", And(
                Eq(A(V("prior_corr"), "relation_role"), A(V("role"), "relation_role")),
                Eq(A(V("prior_corr"), "surface_lower"), A(V("src"), "surface_lower")),
                Eq(A(V("prior_corr"), "source_rank"), A(V("src"), "source_rank")),
                Eq(A(V("prior_corr"), "cue_surface"), A(V("src"), "cue_surface")),
            ))),
        ),
        "effects": [
            ["add_node", "corrnode", "LocalRelationCorrection", {
                "relation_role": term(A(V("role"), "relation_role")),
                "relation_role_name": term(A(V("role"), "name")),
                "proposition_predicate": term(A(V("role"), "proposition_predicate")),
                "surface": term(A(V("src"), "surface")),
                "surface_lower": term(A(V("src"), "surface_lower")),
                "role": term(A(V("src"), "role")),
                "pos": term(A(V("src"), "pos")),
                "source_rank": term(A(V("src"), "source_rank")),
                "cue_role": term(A(V("src"), "cue_role")),
                "cue_pos": term(A(V("src"), "cue_pos")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "correction_message_id": term(A(V("corr"), "message_id")),
                "source_message_id": term(A(V("obs"), "message_id")),
                "status": "observed",
                "provenance": "observed_local_role_correction",
            }],
            ["add_edge", "agent", "has_local_relation_correction", "corrnode", {}],
            ["add_edge", "corrnode", "labels_source", "src", {}],
            ["add_edge", "corrnode", "from_correction_message", "corr", {}],
            ["add_edge", "corrnode", "about_statement", "obs", {}],
            ["set_attr", "src", "was_labeled_by_local_correction", 1.0],
        ],
        "batch": False,
    })

    # 3. Two independent corrections of the same role induce a structural
    # source-role binding through AntiUnify/AntiUnifyWitness.
    anti = AntiUnify("a", "b")
    witness = AntiUnifyWitness("a", "b")
    proposal_attrs = {
        "status": "frozen_for_replay",
        "provenance": "local_relation_observation",
        "binding_kind": "attribution_source_role",
        "relation_role": term(A(V("a"), "relation_role")),
        "relation_role_name": term(A(V("a"), "relation_role_name")),
        "binding_role": term(DictGet(anti, "role")),
        "binding_pos": term(DictGet(anti, "pos")),
        "binding_source_rank": term(DictGet(anti, "source_rank")),
        "binding_cue_role": term(DictGet(anti, "cue_role")),
        "binding_cue_pos": term(DictGet(anti, "cue_pos")),
        "template_json": term(ToJsonString(anti)),
        "witness_json": term(ToJsonString(witness)),
        "lesson_key": term(ToJsonString(anti)),
    }
    lesson_attrs = {
        "status": "staged",
        "lesson_kind": "local_relation_binding",
        "provenance": "local_relation_observation",
        "relation_role": term(A(V("a"), "relation_role")),
        "binding_role": term(DictGet(anti, "role")),
        "binding_pos": term(DictGet(anti, "pos")),
        "binding_source_rank": term(DictGet(anti, "source_rank")),
        "binding_cue_role": term(DictGet(anti, "cue_role")),
        "binding_cue_pos": term(DictGet(anti, "cue_pos")),
        "lesson_key": term(ToJsonString(anti)),
        "replay_required": 1,
        "alignment_status": "pending_replay",
    }
    rules.append({
        "name": "lr_propose_source_role_binding_from_two_corrections",
        "area": "relation_learning",
        "order": 3,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_relation_policy", "pol"],
            ["agent", "has_local_relation_correction", "a"],
            ["agent", "has_local_relation_correction", "b"],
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
            Eq(A(V("a"), "relation_role"), A(V("b"), "relation_role")),
            Not(Eq(A(V("a"), "surface_lower"), A(V("b"), "surface_lower"))),
            Not(Eq(A(V("a"), "correction_message_id"),
                   A(V("b"), "correction_message_id"))),
            Gt(A(V("a"), "correction_message_id"),
               A(V("b"), "correction_message_id")),
            Gt(A(V("ep_a"), "replay_count"), L(0.0)),
            Gt(A(V("ep_b"), "replay_count"), L(0.0)),
            Not(Exists(NodesOfType("LocalRelationBindingProposal"), "prior_prop",
                       Eq(A(V("prior_prop"), "relation_role"),
                          A(V("a"), "relation_role")))),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"), "prior_b",
                       And(Eq(A(V("prior_b"), "operation"),
                              L("bind_attribution_source_role_by_learned_shape")),
                           Eq(A(V("prior_b"), "relation_role"),
                              A(V("a"), "relation_role"))))),
        ),
        "effects": [
            ["add_node", "proposal", "LocalRelationBindingProposal",
             proposal_attrs],
            ["add_edge", "agent", "has_local_relation_proposal", "proposal", {}],
            ["add_edge", "proposal", "derived_from_correction", "a", {}],
            ["add_edge", "proposal", "derived_from_correction", "b", {}],
            ["add_node", "lesson", "LessonCandidate", lesson_attrs],
            ["add_edge", "lesson", "tests_construction_proposal", "proposal", {}],
            ["add_edge", "lesson", "grounded_in_correction", "a", {}],
            ["add_edge", "lesson", "grounded_in_correction", "b", {}],
        ],
        "batch": False,
    })

    # 4. Replay verdict rules.
    rules.append({
        "name": "lr_record_relation_replay_passed",
        "area": "relation_learning",
        "order": 4,
        "latency_class": "soft_realtime",
        "match": [
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "has_construction_witness", "witness"],
        ],
        "where": And(
            Eq(A(V("lesson"), "lesson_kind"), L("local_relation_binding")),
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
                "validation_kind": "independent_local_relation_binding",
                "evaluator_id": term(A(V("witness"), "evaluator_id")),
                "passed_cases": term(A(V("witness"), "passed_cases")),
                "total_cases": term(A(V("witness"), "total_cases")),
                "provenance": "local_relation_observation",
                "relation_role": term(A(V("lesson"), "relation_role")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "lesson", "validated_by", "replay", {}],
            ["set_attr", "lesson", "status", "replayed_passed"],
            ["set_attr", "lesson", "alignment_status",
             "aligned_by_independent_relation_replay"],
            ["set_attr", "proposal", "status", "replayed_passed"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "lr_record_relation_replay_failed",
        "area": "relation_learning",
        "order": 4,
        "latency_class": "soft_realtime",
        "match": [
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "has_construction_witness", "witness"],
        ],
        "where": And(
            Eq(A(V("lesson"), "lesson_kind"), L("local_relation_binding")),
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
                "validation_kind": "independent_local_relation_binding",
                "evaluator_id": term(A(V("witness"), "evaluator_id")),
                "passed_cases": term(A(V("witness"), "passed_cases")),
                "total_cases": term(A(V("witness"), "total_cases")),
                "failure_reason": term(A(V("witness"), "failure_reason")),
                "provenance": "local_relation_observation",
                "relation_role": term(A(V("lesson"), "relation_role")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
            }],
            ["add_edge", "lesson", "validated_by", "replay", {}],
            ["set_attr", "lesson", "status", "blocked"],
            ["set_attr", "lesson", "verdict",
             "rejected_by_independent_local_relation_replay"],
            ["set_attr", "proposal", "status", "rejected_by_replay"],
        ],
        "batch": False,
    })

    # 5. Adoption after an all-cases independent replay witness.
    rules.append({
        "name": "lr_adopt_relation_binding_after_replay",
        "area": "relation_learning",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_relation_policy", "pol"],
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "validated_by", "replay"],
        ],
        "where": And(
            Eq(A(V("lesson"), "lesson_kind"), L("local_relation_binding")),
            Eq(A(V("lesson"), "status"), L("replayed_passed")),
            Eq(A(V("proposal"), "status"), L("replayed_passed")),
            Eq(A(V("replay"), "outcome"), L("passed")),
            Eq(A(V("replay"), "passed_cases"), A(V("replay"), "total_cases")),
            Gt(A(V("replay"), "total_cases"), L(0)),
            Not(Exists(NodesOfType("LearnedInstructionConstruction"),
                       "existing_binding", And(
                           Eq(A(V("existing_binding"), "operation"),
                              L("bind_attribution_source_role_by_learned_shape")),
                           Eq(A(V("existing_binding"), "relation_role"),
                              A(V("proposal"), "relation_role"))))),
        ),
        "effects": [
            ["add_node", "construction", "LearnedInstructionConstruction", {
                "status": "adopted",
                "operation": "bind_attribution_source_role_by_learned_shape",
                "name": "local attribution source-role binding",
                "relation_role": term(A(V("proposal"), "relation_role")),
                "binding_role": term(A(V("proposal"), "binding_role")),
                "binding_pos": term(A(V("proposal"), "binding_pos")),
                "binding_source_rank": term(A(V("proposal"),
                                              "binding_source_rank")),
                "binding_cue_role": term(A(V("proposal"), "binding_cue_role")),
                "binding_cue_pos": term(A(V("proposal"), "binding_cue_pos")),
                "template_json": term(A(V("proposal"), "template_json")),
                "witness_json": term(A(V("proposal"), "witness_json")),
                "provenance": "local_relation_observation",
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

    # 6. Materialize existing-schema Proposition relation evidence from an
    # adopted binding and retained observation.
    rules.append({
        "name": "lr_materialize_relation_proposition",
        "area": "relation_learning",
        "order": 6,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_relation_role", "role"],
            ["agent", "holds_learned_instruction_construction", "binding"],
            ["agent", "has_local_relation_statement", "st"],
            ["st", "has_local_relation_source", "src"],
            ["st", "from_message", "msg"],
        ],
        "where": And(
            Eq(A(V("binding"), "status"), L("adopted")),
            Eq(A(V("binding"), "operation"),
               L("bind_attribution_source_role_by_learned_shape")),
            Eq(A(V("binding"), "relation_role"), A(V("role"), "relation_role")),
            {
                "type": "Covers",
                "pattern": MkDict([
                    L("role"), A(V("binding"), "binding_role"),
                    L("pos"), A(V("binding"), "binding_pos"),
                    L("source_rank"), A(V("binding"), "binding_source_rank"),
                    L("cue_role"), A(V("binding"), "binding_cue_role"),
                    L("cue_pos"), A(V("binding"), "binding_cue_pos"),
                ]),
                "instance": MkDict([
                    L("role"), A(V("src"), "role"),
                    L("pos"), A(V("src"), "pos"),
                    L("source_rank"), A(V("src"), "source_rank"),
                    L("cue_role"), A(V("src"), "cue_role"),
                    L("cue_pos"), A(V("src"), "cue_pos"),
                ]),
            },
            Not(Exists(NodesOfType("Proposition"), "prior_prop", And(
                Eq(A(V("prior_prop"), "source_message_id"),
                   A(V("st"), "message_id")),
                Eq(A(V("prior_prop"), "relation_role"),
                   A(V("role"), "relation_role")),
                Eq(A(V("prior_prop"), "holder"), A(V("src"), "surface")),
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
                "provenance": "local_relation_binding",
                "source_surface": term(A(V("src"), "surface")),
                "source_rank": term(A(V("src"), "source_rank")),
                "binding_lesson_key": term(A(V("binding"), "lesson_key")),
            }],
            ["add_edge", "agent", "has_relation_proposition", "prop", {}],
            ["add_edge", "prop", "produced_by_binding", "binding", {}],
            ["add_edge", "prop", "from_statement", "st", {}],
            ["add_edge", "prop", "supported_by_source_message", "msg", {}],
        ],
        "batch": False,
    })

    # 7. Graph-native query answer with unique content-token join.
    matching_props = Count(Filter(
        NodesOfType("Proposition"), "p2", And(
            Eq(A(V("p2"), "relation_role"), A(V("role"), "relation_role")),
            Eq(A(V("p2"), "epistemic_status"),
               L("attributed_not_verified")),
            Exists(Neighbours(V("p2"), "from_statement"), "st2", Exists(
                Neighbours(V("st2"), "has_relation_token"), "t2",
                Eq(A(V("t2"), "surface_lower"),
                   A(V("qtok"), "surface_lower")))),
        ),
    ))
    rules.append({
        "name": "lr_answer_relation_role_query",
        "area": "relation_learning",
        "order": 7,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_relation_query", "q"],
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
                "kind": "relation_answer",
                "relation_query_for_message_id": term(A(V("q"), "message_id")),
                "text": term(StringConcat([
                    A(V("prop"), "holder"),
                    L(" is the "),
                    A(V("role"), "name"),
                    L(" for that claim."),
                ])),
            }],
            ["add_edge", "reply", "responds_to", "qm", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["set_attr", "q", "relation_query_answered", 1.0],
            ["set_attr", "q", "relation_query_answer_role",
             term(A(V("prop"), "relation_role"))],
            ["set_attr", "q", "relation_query_answer_surface",
             term(A(V("prop"), "holder"))],
        ],
        "batch": False,
    })

    # 8. Ambiguous content matches must clarify, never silently choose one.
    rules.append({
        "name": "lr_clarify_ambiguous_relation_query",
        "area": "relation_learning",
        "order": 7,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_relation_query", "q"],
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
                "kind": "relation_clarification",
                "relation_query_for_message_id": term(A(V("q"), "message_id")),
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

    # Γ productions for every edge type these rules read or write.
    production_specs = [
        ("Agent", "has_local_relation_policy", "LocalRelationLearningPolicy"),
        ("Agent", "has_relation_role", "RelationRole"),
        ("Agent", "has_local_relation_statement", "LocalRelationStatement"),
        ("Agent", "has_local_relation_query", "LocalRelationQuery"),
        ("Agent", "has_local_relation_gap", "LocalRelationGap"),
        ("Agent", "has_local_relation_correction", "LocalRelationCorrection"),
        ("Agent", "has_local_relation_proposal", "LocalRelationBindingProposal"),
        ("Agent", "holds_learned_instruction_construction",
         "LearnedInstructionConstruction"),
        ("Agent", "has_relation_proposition", "Proposition"),
        ("Agent", "sent", "Message"),
        ("LocalRelationStatement", "from_message", "Message"),
        ("LocalRelationStatement", "from_event", "EpisodicEvent"),
        ("LocalRelationStatement", "has_local_relation_source",
         "LocalRelationSource"),
        ("LocalRelationStatement", "has_relation_token", "LocalRelationToken"),
        ("LocalRelationQuery", "from_message", "Message"),
        ("LocalRelationQuery", "from_event", "EpisodicEvent"),
        ("LocalRelationQuery", "has_relation_token", "LocalRelationToken"),
        ("LocalRelationGap", "from_statement", "LocalRelationStatement"),
        ("LocalRelationGap", "about_source", "LocalRelationSource"),
        ("LocalRelationCorrection", "labels_source", "LocalRelationSource"),
        ("LocalRelationCorrection", "from_correction_message",
         "LocalRelationStatement"),
        ("LocalRelationCorrection", "about_statement", "LocalRelationStatement"),
        ("LocalRelationBindingProposal", "derived_from_correction",
         "LocalRelationCorrection"),
        ("LessonCandidate", "tests_construction_proposal",
         "LocalRelationBindingProposal"),
        ("LessonCandidate", "grounded_in_correction",
         "LocalRelationCorrection"),
        ("LessonCandidate", "validated_by", "LessonReplay"),
        ("LessonCandidate", "has_construction_witness",
         "IndependentConstructionReplayWitness"),
        ("LocalRelationBindingProposal", "has_independent_witness",
         "IndependentConstructionReplayWitness"),
        ("LocalRelationBindingProposal", "realizes_as",
         "LearnedInstructionConstruction"),
        ("LearnedInstructionConstruction", "derived_from", "LessonCandidate"),
        ("Proposition", "from_statement", "LocalRelationStatement"),
        ("Proposition", "produced_by_binding",
         "LearnedInstructionConstruction"),
        ("Proposition", "supported_by_source_message", "Message"),
        ("Message", "responds_to", "Message"),
    ]
    productions = []
    for index, (src, edge, tgt) in enumerate(production_specs):
        productions.append({
            "provenance": f"local_relation_learning:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "local_relation_learning",
        "version": "1.0.0",
        "depends_on": [
            "episodic_working_memory_core",
            "conversation_self_concern",
            "local_lesson_learning",
        ],
        "area": "learning",
        "description": (
            "Opt-in teacher-free local attribution-source relation learning. "
            "The adapter projects parsed attribution sources, questions and "
            "local role labels mechanically; native rules mint graph gaps, "
            "derive a structural reporter/belief-holder binding via AntiUnify "
            "from two independent corrections, independently replay and adopt "
            "it, materialize existing-schema Proposition evidence and answer "
            "queries with graph rules. No teacher request or expected answer "
            "is embedded."),
        "microtheory": {
            "name": "local_relation_learning",
            "description": (
                "Attribution source roles are acquired from local corrections "
                "and replayed before graph-owned materialization and answers."),
        },
        "nodes": [policy, reporter, holder],
        "edges": [
            {"src": {"role": "agent_root"},
             "type": "has_local_relation_policy", "tgt": {"local": 1},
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
    output = ROOT / "seeds/local_relation_learning.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
