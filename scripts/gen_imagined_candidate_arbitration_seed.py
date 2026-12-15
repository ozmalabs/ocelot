#!/usr/bin/env python3
"""Generate P5.E4.3's opt-in imagined-plan arbitration handoff."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds" / "imagined_candidate_arbitration.json"
AREA = "imagined_candidate_arbitration"


def V(n): return {"type": "Var", "name": n}
def L(x): return {"type": "Lit", "value": x}
def A(n, k): return {"type": "Attr", "node": V(n), "key": k}
def N(n, e): return {"type": "Neighbours", "node": V(n), "edge_type": e, "any_type": False}
def T(x): return {"__term__": x}
def Eq(a, b): return {"type": "Eq", "a": a, "b": b}
def And(*xs): return {"type": "And", "items": list(xs)}
def Not(x): return {"type": "Not", "arg": x}
def Gte(a, b): return {"type": "Gte", "a": a, "b": b}
def Gt(a, b): return {"type": "Gt", "a": a, "b": b}
def IfThenElse(c, a, b): return {"type": "IfThenElse", "cond": c,
                                  "then": a, "other": b}
def Count(value): return {"type": "Count", "source": value}
def Concat(*items): return {"type": "StringConcat", "parts": list(items)}
def SortBy(source, name, key):
    return {"type": "SortBy", "source": source, "var_name": name, "key": key}
def IndexedMap(source, item, index, value):
    return {"type": "IndexedMap", "source": source, "item_name": item,
            "index_name": index, "value": value}
def Vec(*items): return {"type": "Vec", "items": list(items)}
def IndexAt(sequence, index):
    return {"type": "IndexAt", "seq": sequence, "index": index}
def NeighboursOf(node, edge_type):
    return {"type": "Neighbours", "node": node, "edge_type": edge_type,
            "any_type": False}
def AttrOf(node, key):
    return {"type": "Attr", "node": node, "key": key}


def _inner_dimension_count(sequence):
    return IfThenElse(Gt(Count(sequence), L(0)),
                      Count(IndexAt(sequence, L(0))), L(0))


def grounded_goal_invariant_id(goal_state):
    goal_ref = V(goal_state)
    invariant_id = AttrOf(goal_ref, "capability_invariant_id")
    grounded_link = Exists(
        NeighboursOf(goal_ref, "describes_capability_outcome"), "outcome",
        Exists(
            NeighboursOf(V("outcome"), "preserves_capability_invariant"),
            "invariant",
            Eq(AttrOf(V("invariant"), "invariant_id"), invariant_id),
        ),
    )
    return IfThenElse(And(Not(Eq(invariant_id, L(None))), grounded_link),
                      invariant_id, L(None))


def Exists(source, name, predicate):
    return {"type": "Exists", "source": source, "var_name": name, "predicate": predicate}


def projection(episode, policy, candidate, field):
    return {"type": "FutureManifoldProjection", "episode": V(episode),
            "policy": V(policy), "source": V(candidate), "field": field}


def request_identity():
    return {"type": "StringConcat", "parts": [
        L("imagined:"), A("planner_request", "request_id"),
        L(":"), A("candidate", "path_identity")
    ]}


def unique_reflex(action_key, reflex="reflex", agent="agent"):
    duplicate = Exists(
        N(agent, "has_reflex"), "other_reflex",
        And(Eq(A("other_reflex", "name"), action_key),
            Not(Eq(V("other_reflex"), V(reflex)))),
    )
    return And(Eq(A(reflex, "name"), action_key), Not(duplicate))


def duplicate_reflex(action_key, agent="agent"):
    return Exists(
        N(agent, "has_reflex"), "reflex_a",
        Exists(N(agent, "has_reflex"), "reflex_b",
               And(Eq(A("reflex_a", "name"), action_key),
                   Eq(A("reflex_b", "name"), action_key),
                   Not(Eq(V("reflex_a"), V("reflex_b"))))),
    )


def unresolved_reflex(action_key, agent="agent"):
    missing = Not(Exists(N(agent, "has_reflex"), "available_reflex",
                          Eq(A("available_reflex", "name"), action_key)))
    return Or(missing, duplicate_reflex(action_key, agent))


def reopen_rule():
    native_feasible = And(
        Eq(projection("episode", "manifold_policy", "candidate", "support"), L(1.0)),
        Eq(projection("episode", "manifold_policy", "candidate", "resolved"), L(1.0)),
        Eq(projection("episode", "manifold_policy", "candidate", "loss"), L(0.0)),
        Eq(projection("episode", "manifold_policy", "candidate", "information_loss"), L(0.0)),
        Gte(projection("episode", "manifold_policy", "candidate", "horizon"),
            A("planner_request", "required_horizon")),
    )
    return {
        "name": "ica_reopen_current_feasible_imagined_candidate", "area": AREA,
        "order": 1, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["agent", "has_reflex", "reflex"],
                  ["agent", "has_cognition_plan_request", "planner_request"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["planner_request", "has_dual_process_context", "context"],
                  ["context", "has_system_two_escalation", "escalation"],
                  ["agent", "has_cognition_manifold_policy", "manifold_policy"],
                  ["agent", "has_cognition_manifold_episode", "episode"],
                  ["candidate", "has_terminal_path_arrival", "terminal_arrival"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            Eq(A("planner_request", "status"), L("solved")),
            Eq(A("candidate", "status"), L("proposal")),
            Eq(A("candidate", "provenance_kind"), L("imagined")),
            Eq(A("candidate", "grounding_status"), L("ungrounded")),
            Eq(A("candidate", "observation_status"), L("not_observed")),
            Eq(A("candidate", "arbitration_consumed"), L(0.0)),
            Eq(A("context", "status"), L("escalated")),
            Eq(A("escalation", "status"), L("requested")),
            Eq(A("context", "epoch"), A("planner_request", "source_epoch")),
            Eq(A("context", "active_goal_id"), A("planner_request", "goal_id")),
            Eq(A("context", "active_model_id"), A("planner_request", "model_id")),
            Eq(A("policy", "current_source_epoch"), A("planner_request", "source_epoch")),
            Eq(A("policy", "current_model_id"), A("planner_request", "model_id")),
            Eq(A("policy", "current_model_epoch"), A("planner_request", "model_epoch")),
            Eq(A("policy", "current_goal_id"), A("planner_request", "goal_id")),
            Eq(A("policy", "current_goal_epoch"), A("planner_request", "goal_epoch")),
            Eq(A("policy", "current_manifold_id"), A("planner_request", "manifold_id")),
            Eq(A("policy", "current_manifold_epoch"), A("planner_request", "manifold_epoch")),
            Eq(A("candidate", "model_epoch"), A("planner_request", "model_epoch")),
            Eq(A("candidate", "goal_epoch"), A("planner_request", "goal_epoch")),
            Eq(A("candidate", "manifold_epoch"), A("planner_request", "manifold_epoch")),
            Eq(A("candidate", "first_action_key"), A("terminal_arrival", "root_action_key")),
            Eq(A("reflex", "name"), A("candidate", "first_action_key")),
            unique_reflex(A("candidate", "first_action_key")),
            native_feasible,
        ),
        "effects": [
            ["add_node", "revision", "SystemTwoDecisionRevision", {
                "status": "reopened", "decision_kind": "imagined_plan",
                "request_id": T(A("planner_request", "request_id")),
                "candidate_id": T(A("candidate", "path_identity")),
                "owner_id": T(A("planner_request", "owner_id")),
                "source_epoch": T(A("planner_request", "source_epoch")),
                "model_id": T(A("planner_request", "model_id")),
                "model_epoch": T(A("planner_request", "model_epoch")),
                "goal_id": T(A("planner_request", "goal_id")),
                "goal_epoch": T(A("planner_request", "goal_epoch")),
                "manifold_id": T(A("planner_request", "manifold_id")),
                "manifold_epoch": T(A("planner_request", "manifold_epoch")),
                "action_key": T(A("candidate", "first_action_key")),
                "path_identity": T(A("candidate", "path_identity")),
                "planner_relational_projection_trace": T(
                    A("candidate", "planner_relational_projection_trace")),
                "decision_weight_profile_id": T(A("candidate", "decision_weight_profile_id")),
                "decision_weight_signature": T(A("candidate", "decision_weight_signature")),
                "weighted_decision_score": T(A("candidate", "weighted_decision_score")),
                "decision_weight_scope": T(A("candidate", "decision_weight_scope")),
                "provenance_kind": "imagined", "grounding_status": "ungrounded",
            }],
            ["add_edge", "planner_request", "has_system_two_decision_revision", "revision", {}],
            ["add_edge", "context", "has_system_two_decision_revision", "revision", {}],
            ["add_edge", "candidate", "has_system_two_decision_revision", "revision", {}],
            ["add_node", "action_request", "ActionRequest", {
                "status": "selected", "request_id": T(request_identity()),
                "source_epoch": T(A("planner_request", "source_epoch")),
                "action_key": T(A("candidate", "first_action_key")),
                "sink_route": T(A("reflex", "response")),
                "task_context_id": T(A("planner_request", "request_id")),
                "expected_state_key": T(A("candidate", "first_successor_state_key")),
                "planner_relational_projection_trace": T(
                    A("candidate", "planner_relational_projection_trace")),
                "decision_weight_profile_id": T(A("candidate", "decision_weight_profile_id")),
                "decision_weight_signature": T(A("candidate", "decision_weight_signature")),
                "weighted_decision_score": T(A("candidate", "weighted_decision_score")),
                "decision_weight_scope": T(A("candidate", "decision_weight_scope")),
                "candidate_provenance": "imagined", "observation_status": "not_observed",
            }],
            ["add_edge", "agent", "has_action_request", "action_request", {}],
            ["add_edge", "revision", "has_action_request", "action_request", {}],
            ["set_attr", "candidate", "arbitration_consumed", 1.0],
        ],
    }


def block_candidate_without_unique_reflex_rule():
    return {
        "name": "ica_block_candidate_without_unique_first_reflex", "area": AREA,
        "order": 1, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "planner_request"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            Eq(A("planner_request", "status"), L("solved")),
            Eq(A("candidate", "status"), L("proposal")),
            Eq(A("candidate", "provenance_kind"), L("imagined")),
            Eq(A("candidate", "arbitration_consumed"), L(0.0)),
            unresolved_reflex(A("candidate", "first_action_key")),
        ),
        "effects": [["set_attr", "candidate", "status", "blocked"],
                    ["set_attr", "candidate", "grounding_status", "unexecutable"],
                    ["set_attr", "candidate", "whole_path_status", "unexecutable_first_step"],
                    ["set_attr", "candidate", "arbitration_consumed", 1.0],
                    ["set_attr", "candidate", "cancellation_reason", "missing_or_ambiguous_reflex"]],
    }


def cancel_stale_unopened_candidate_rule():
    stale = Or(
        Not(Eq(A("policy", "current_source_epoch"), A("planner_request", "source_epoch"))),
        Not(Eq(A("policy", "current_model_id"), A("planner_request", "model_id"))),
        Not(Eq(A("policy", "current_model_epoch"), A("planner_request", "model_epoch"))),
        Not(Eq(A("policy", "current_goal_id"), A("planner_request", "goal_id"))),
        Not(Eq(A("policy", "current_goal_epoch"), A("planner_request", "goal_epoch"))),
        Not(Eq(A("policy", "current_manifold_id"), A("planner_request", "manifold_id"))),
        Not(Eq(A("policy", "current_manifold_epoch"), A("planner_request", "manifold_epoch"))),
        Not(Eq(A("candidate", "model_epoch"), A("planner_request", "model_epoch"))),
        Not(Eq(A("candidate", "goal_epoch"), A("planner_request", "goal_epoch"))),
        Not(Eq(A("candidate", "manifold_epoch"), A("planner_request", "manifold_epoch"))),
    )
    return {
        "name": "ica_cancel_stale_unopened_candidate", "area": AREA,
        "order": 1, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "planner_request"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("planner_request", "status"), L("solved")),
                      Eq(A("candidate", "status"), L("proposal")),
                      Eq(A("candidate", "arbitration_consumed"), L(0.0)), stale),
        "effects": [["set_attr", "candidate", "status", "cancelled"],
                    ["set_attr", "candidate", "arbitration_consumed", 1.0],
                    ["set_attr", "candidate", "cancellation_reason", "snapshot_changed"]],
    }


def cancel_stale_authorization_rule():
    stale = Or(
        Not(Eq(A("policy", "current_model_epoch"), A("revision", "model_epoch"))),
        Not(Eq(A("policy", "current_goal_epoch"), A("revision", "goal_epoch"))),
        Not(Eq(A("policy", "current_manifold_epoch"), A("revision", "manifold_epoch"))),
        Not(Eq(A("policy", "current_source_epoch"), A("revision", "source_epoch"))),
        Not(Eq(A("policy", "current_model_id"), A("revision", "model_id"))),
        Not(Eq(A("policy", "current_goal_id"), A("revision", "goal_id"))),
        Not(Eq(A("policy", "current_manifold_id"), A("revision", "manifold_id"))),
    )
    return {
        "name": "ica_cancel_stale_action_and_revoke_authorization", "area": AREA,
        "order": 2, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_system_two_decision_revision", "revision"],
                  ["revision", "has_action_request", "action_request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("revision", "status"), L("reopened")),
                      Or(Eq(A("action_request", "status"), L("proposed")),
                         Eq(A("action_request", "status"), L("selected")),
                         Eq(A("action_request", "status"), L("authorized"))), stale),
        "effects": [["set_attr", "revision", "status", "cancelled"],
                    ["set_attr", "action_request", "status", "withheld"],
                    ["set_attr", "action_request", "terminal_reason", "snapshot_changed"]],
    }


def revoke_stale_authorization_rule():
    return {
        "name": "ica_revoke_authorization_after_snapshot_change", "area": AREA,
        "order": 3, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["agent", "has_action_request", "action_request"],
                  ["action_request", "has_action_authorization", "authorization"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("action_request", "status"), L("withheld")),
                      Eq(A("action_request", "terminal_reason"), L("snapshot_changed")),
                      Eq(A("authorization", "status"), L("pending"))),
        "effects": [["set_attr", "authorization", "status", "revoked"]],
    }


def ground_only_after_observation_rule():
    return {
        "name": "ica_ground_after_matching_sink_receipt_and_observation", "area": AREA,
        "order": 3, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["revision", "has_action_request", "action_request"],
                  ["action_request", "has_action_authorization", "authorization"],
                  ["action_request", "has_action_observation", "observation"],
                  ["context", "has_system_two_decision_revision", "revision"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("action_request", "status"), L("emitted")),
                      Eq(A("action_request", "candidate_provenance"), L("imagined")),
                      Eq(A("authorization", "status"), L("consumed")),
                      Eq(A("authorization", "request_id"), A("action_request", "request_id")),
                      Eq(A("authorization", "action_key"), A("action_request", "action_key")),
                      Eq(A("authorization", "source_epoch"), A("action_request", "source_epoch")),
                      Eq(A("observation", "status"), L("verified")),
                      Eq(A("observation", "action_request_id"), A("action_request", "request_id")),
                      Eq(A("observation", "sink_receipt_id"), A("action_request", "sink_receipt_id")),
                      Eq(A("observation", "source_epoch"), A("action_request", "source_epoch")),
                      Eq(A("observation", "observed_state_key"), A("action_request", "expected_state_key")),
                      Eq(A("candidate", "grounding_status"), L("ungrounded"))),
        "effects": [["set_attr", "candidate", "grounding_status", "first_action_grounded"],
                    ["set_attr", "candidate", "observation_status", "observed"],
                    ["set_attr", "revision", "status", "observed"],
                    ["set_attr", "revision", "grounding_status", "grounded"],
                    ["set_attr", "context", "status", "committed"],
                    ["set_attr", "context", "route", "system_two"]],
    }


def candidate_path_closure_rules():
    """Materialize the path arrivals belonging to this candidate only."""
    return [
        {
            "name": "ica_seed_candidate_path_membership", "area": AREA,
            "order": 4, "latency_class": "hard_realtime", "batch": False,
            "match": [["planner_request", "has_imagined_plan_candidate", "candidate"],
                      ["candidate", "has_terminal_path_arrival", "arrival"]],
            "where": Not(Exists(N("candidate", "has_candidate_path_arrival"), "known",
                                 Eq(V("known"), V("arrival")))),
            "effects": [["add_edge", "candidate", "has_candidate_path_arrival", "arrival", {}]],
        },
        {
            "name": "ica_extend_candidate_path_membership_to_parent", "area": AREA,
            "order": 4, "latency_class": "hard_realtime", "batch": False,
            "match": [["planner_request", "has_imagined_plan_candidate", "candidate"],
                      ["candidate", "has_candidate_path_arrival", "arrival"],
                      ["arrival", "parent_path_arrival", "parent"]],
            "where": And(
                Or(Eq(A("parent", "path_kind"), L("origin")),
                   Eq(A("parent", "path_kind"), L("step"))),
                Not(Exists(N("candidate", "has_candidate_path_arrival"), "known",
                            Eq(V("known"), V("parent")))),
            ),
            "effects": [["add_edge", "candidate", "has_candidate_path_arrival", "parent", {}]],
        },
    ]


def initialize_procedure_invocation_rule():
    return {
        "name": "ica_initialize_candidate_path_invocation", "area": AREA,
        "order": 5, "latency_class": "hard_realtime", "batch": False,
        "match": [["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "has_candidate_path_arrival", "first_arrival"],
                  ["first_arrival", "parent_path_arrival", "origin"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["revision", "has_action_request", "action_request"],
                  ["candidate", "has_terminal_path_arrival", "terminal"]],
        "where": And(
            Eq(A("first_arrival", "path_kind"), L("step")),
            Eq(A("origin", "path_kind"), L("origin")),
            Eq(A("action_request", "status"), L("selected")),
            Eq(A("first_arrival", "action_key"), A("action_request", "action_key")),
            Not(Exists(N("candidate", "has_procedure_invocation"), "existing", L(True))),
        ),
        "effects": [
            ["add_node", "invocation", "ProcedureInvocation", {
                "status": "active", "current_step_index": 1.0,
                "verified_step_count": 0.0,
                "source_epoch": T(A("action_request", "source_epoch")),
                "path_identity": T(A("candidate", "path_identity")),
                "terminal_depth": T(A("terminal", "depth")),
            }],
            ["add_edge", "candidate", "has_procedure_invocation", "invocation", {}],
            ["add_edge", "invocation", "invokes_candidate", "candidate", {}],
            ["add_edge", "invocation", "has_terminal_path_arrival", "terminal", {}],
            ["add_edge", "invocation", "current_path_arrival", "first_arrival", {}],
            ["add_edge", "invocation", "has_pending_action", "action_request", {}],
            ["add_edge", "action_request", "has_procedure_invocation", "invocation", {}],
            ["add_edge", "action_request", "has_path_arrival", "first_arrival", {}],
            ["set_attr", "action_request", "procedure_step_index", 1.0],
        ],
    }


def _verified_invocation_step(invocation, action_request, authorization, observation):
    return And(
        Eq(A(invocation, "status"), L("active")),
        Eq(A(action_request, "status"), L("emitted")),
        Eq(A(action_request, "candidate_provenance"), L("imagined")),
        Eq(A(action_request, "procedure_step_index"), A(invocation, "current_step_index")),
        Eq(A(authorization, "status"), L("consumed")),
        Eq(A(authorization, "request_id"), A(action_request, "request_id")),
        Eq(A(authorization, "action_key"), A(action_request, "action_key")),
        Eq(A(authorization, "sink_route"), A(action_request, "sink_route")),
        Eq(A(authorization, "source_epoch"), A(action_request, "source_epoch")),
        Eq(A(observation, "status"), L("verified")),
        Eq(A(observation, "action_request_id"), A(action_request, "request_id")),
        Eq(A(observation, "sink_receipt_id"), A(action_request, "sink_receipt_id")),
        Eq(A(observation, "source_epoch"), A(action_request, "source_epoch")),
        Eq(A(observation, "observed_state_key"), A(action_request, "expected_state_key")),
    )


def invocation_snapshot_matches(policy, revision):
    return And(
        Eq(A(policy, "current_source_epoch"), A(revision, "source_epoch")),
        Eq(A(policy, "current_model_id"), A(revision, "model_id")),
        Eq(A(policy, "current_model_epoch"), A(revision, "model_epoch")),
        Eq(A(policy, "current_goal_id"), A(revision, "goal_id")),
        Eq(A(policy, "current_goal_epoch"), A(revision, "goal_epoch")),
        Eq(A(policy, "current_manifold_id"), A(revision, "manifold_id")),
        Eq(A(policy, "current_manifold_epoch"), A(revision, "manifold_epoch")),
    )


def cancel_stale_procedure_invocation_rule():
    stale = Not(invocation_snapshot_matches("policy", "revision"))
    return {
        "name": "ica_cancel_invocation_on_snapshot_change", "area": AREA,
        "order": 5, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["candidate", "has_procedure_invocation", "invocation"],
                  ["invocation", "has_pending_action", "action_request"],
                  ["action_request", "has_procedure_invocation", "invocation"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            Eq(A("invocation", "status"), L("active")),
            Or(Eq(A("action_request", "status"), L("proposed")),
               Eq(A("action_request", "status"), L("selected")),
               Eq(A("action_request", "status"), L("authorized"))),
            stale,
        ),
        "effects": [["set_attr", "invocation", "status", "cancelled"],
                    ["set_attr", "action_request", "status", "withheld"],
                    ["set_attr", "action_request", "terminal_reason", "snapshot_changed"],
                    ["set_attr", "candidate", "whole_path_status", "cancelled"]],
    }


def halt_failed_procedure_step_rule():
    return {
        "name": "ica_halt_invocation_after_wrong_verified_successor", "area": AREA,
        "order": 5, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "has_procedure_invocation", "invocation"],
                  ["invocation", "has_pending_action", "action_request"],
                  ["action_request", "has_procedure_invocation", "invocation"],
                  ["action_request", "has_action_authorization", "authorization"],
                  ["action_request", "has_action_observation", "observation"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("action_request", "status"), L("emitted")),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action_request", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action_request", "sink_receipt_id")),
            Eq(A("authorization", "request_id"), A("action_request", "request_id")),
            Eq(A("authorization", "action_key"), A("action_request", "action_key")),
            Eq(A("authorization", "source_epoch"), A("action_request", "source_epoch")),
            Eq(A("observation", "source_epoch"), A("action_request", "source_epoch")),
            Not(Eq(A("observation", "observed_state_key"), A("action_request", "expected_state_key"))),
        ),
        "effects": [["set_attr", "invocation", "status", "halted"],
                    ["set_attr", "candidate", "whole_path_status", "failed_attempt"]],
    }


def advance_procedure_invocation_rule():
    return {
        "name": "ica_advance_invocation_after_verified_path_step", "area": AREA,
        "order": 6, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "has_procedure_invocation", "invocation"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["invocation", "has_pending_action", "action_request"],
                  ["action_request", "has_procedure_invocation", "invocation"],
                  ["action_request", "has_path_arrival", "arrival"],
                  ["arrival", "to_frontier", "observed_frontier"],
                  ["action_request", "has_action_authorization", "authorization"],
                  ["action_request", "has_action_observation", "observation"],
                  ["candidate", "has_candidate_path_arrival", "next_arrival"],
                  ["next_arrival", "parent_path_arrival", "arrival"],
                  ["next_arrival", "via_transition", "transition"],
                  ["next_arrival", "to_frontier", "next_frontier"],
                  ["agent", "has_reflex", "next_reflex"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            invocation_snapshot_matches("policy", "revision"),
            _verified_invocation_step("invocation", "action_request", "authorization", "observation"),
            Eq(A("observation", "observed_state_key"), A("observed_frontier", "state_key")),
            Eq(A("next_arrival", "source_epoch"), A("action_request", "source_epoch")),
            unique_reflex(A("transition", "action_key"), "next_reflex"),
        ),
        "effects": [
            ["add_node", "next_action", "ActionRequest", {
                "status": "selected", "candidate_provenance": "imagined",
                "observation_status": "not_observed",
                "request_id": T({"type": "StringConcat", "parts": [
                    L("imagined:"), A("revision", "request_id"), L(":"),
                    A("invocation", "path_identity"), L(":"),
                    A("next_arrival", "path_identity")]}),
                "source_epoch": T(A("action_request", "source_epoch")),
                "action_key": T(A("transition", "action_key")),
                "sink_route": T(A("next_reflex", "response")),
                "task_context_id": T(A("revision", "request_id")),
                "expected_state_key": T(A("next_frontier", "state_key")),
                "procedure_step_index": T({"type": "Plus", "items": [A("invocation", "current_step_index"), L(1.0)]}),
                "planner_relational_projection_trace": T(
                    A("revision", "planner_relational_projection_trace")),
            }],
            ["add_edge", "agent", "has_action_request", "next_action", {}],
            ["add_edge", "revision", "has_action_request", "next_action", {}],
            ["del_edge", "invocation", "has_pending_action", "action_request"],
            ["del_edge", "invocation", "current_path_arrival", "arrival"],
            ["add_edge", "invocation", "has_pending_action", "next_action", {}],
            ["add_edge", "invocation", "current_path_arrival", "next_arrival", {}],
            ["add_edge", "next_action", "has_procedure_invocation", "invocation", {}],
            ["add_edge", "next_action", "has_path_arrival", "next_arrival", {}],
            ["add_edge", "next_action", "has_parent_action_receipt", "observation", {}],
            ["set_attr", "invocation", "current_step_index",
             T({"type": "Plus", "items": [A("invocation", "current_step_index"), L(1.0)]})],
            ["set_attr", "invocation", "verified_step_count",
             T({"type": "Plus", "items": [A("invocation", "verified_step_count"), L(1.0)]})],
        ],
    }


def halt_invocation_without_unique_successor_reflex_rule():
    action_key = A("transition", "action_key")
    return {
        "name": "ica_halt_invocation_without_unique_successor_reflex", "area": AREA,
        "order": 6, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "has_procedure_invocation", "invocation"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["invocation", "has_pending_action", "action_request"],
                  ["action_request", "has_procedure_invocation", "invocation"],
                  ["action_request", "has_path_arrival", "arrival"],
                  ["arrival", "to_frontier", "observed_frontier"],
                  ["action_request", "has_action_authorization", "authorization"],
                  ["action_request", "has_action_observation", "observation"],
                  ["candidate", "has_candidate_path_arrival", "next_arrival"],
                  ["next_arrival", "parent_path_arrival", "arrival"],
                  ["next_arrival", "via_transition", "transition"],
                  ["next_arrival", "to_frontier", "next_frontier"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            invocation_snapshot_matches("policy", "revision"),
            _verified_invocation_step("invocation", "action_request", "authorization", "observation"),
            Eq(A("observation", "observed_state_key"), A("observed_frontier", "state_key")),
            Eq(A("next_arrival", "source_epoch"), A("action_request", "source_epoch")),
            unresolved_reflex(action_key),
        ),
        "effects": [["set_attr", "invocation", "status", "halted"],
                    ["set_attr", "candidate", "whole_path_status", "unexecutable_successor"],
                    ["set_attr", "candidate", "procedure_failure_reason", "missing_or_ambiguous_reflex"]],
    }


def qualify_complete_procedure_path_rule():
    procedure_id = Concat(L("procedure:"), A("revision", "model_id"), L(":"),
                          A("revision", "request_id"), L(":"),
                          A("candidate", "path_identity"))
    version_id = Concat(procedure_id, L(":v1"))
    ordered_requests = SortBy(N("revision", "has_action_request"), "program_step",
                              A("program_step", "procedure_step_index"))
    path_arrival = IndexAt(N("program_step", "has_path_arrival"), L(0))
    path_transition = IndexAt(NeighboursOf(path_arrival, "via_transition"), L(0))
    source_frontier = IndexAt(NeighboursOf(path_arrival, "from_frontier"), L(0))
    program_term = IndexedMap(
        ordered_requests, "program_step", "program_index",
        Vec(L("step"), V("program_index"), A("program_step", "action_key"),
            AttrOf(source_frontier, "state_key"),
            A("program_step", "expected_state_key"),
            AttrOf(path_transition, "future_manifold_duration"),
            AttrOf(path_transition, "future_manifold_values"),
            AttrOf(path_transition, "future_manifold_times"),
            AttrOf(path_transition, "future_manifold_widths"),
            AttrOf(path_transition, "future_manifold_effort"),
            AttrOf(path_transition, "intervention_unit")),
    )
    role_program_term = IndexedMap(
        ordered_requests, "program_step", "program_index",
        Vec(L("step"), V("program_index"),
            Vec(L("action"), A("program_step", "action_key")),
            Vec(L("input_state"), AttrOf(source_frontier, "state_key")),
            Vec(L("effect_state"), A("program_step", "expected_state_key")),
            Vec(L("operation_profile"),
                Vec(L("duration"), AttrOf(path_transition, "future_manifold_duration")),
                Vec(L("effort"), AttrOf(path_transition, "future_manifold_effort")),
                Vec(L("unit"), AttrOf(path_transition, "intervention_unit"))),
            Vec(L("input_from_previous_receipt"),
                {"type": "Gt", "a": V("program_index"), "b": L(0)}),
            Vec(L("previous_effect_matches_input"), {
                "type": "Or", "items": [
                    {"type": "Eq", "a": V("program_index"), "b": L(0)},
                    {"type": "Eq",
                     "a": AttrOf(IndexAt(ordered_requests, {
                         "type": "Minus", "a": V("program_index"), "b": L(1),
                     }), "expected_state_key"),
                     "b": AttrOf(source_frontier, "state_key")},
                ]}),
            Vec(L("effect_signature"),
                Vec(L("value_channels"), _inner_dimension_count(
                    AttrOf(path_transition, "future_manifold_values"))),
                Vec(L("width_channels"), _inner_dimension_count(
                    AttrOf(path_transition, "future_manifold_widths")))),
        ),
    )
    return {
        "name": "ica_qualify_only_after_terminal_receipt_chain", "area": AREA,
        "order": 7, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["planner_request", "has_goal_state", "goal_state"],
                  ["candidate", "has_procedure_invocation", "invocation"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["candidate", "has_terminal_path_arrival", "terminal"],
                  ["invocation", "has_pending_action", "action_request"],
                  ["action_request", "has_path_arrival", "terminal"],
                  ["action_request", "has_procedure_invocation", "invocation"],
                  ["action_request", "has_action_authorization", "authorization"],
                  ["action_request", "has_action_observation", "observation"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            invocation_snapshot_matches("policy", "revision"),
            _verified_invocation_step("invocation", "action_request", "authorization", "observation"),
            Eq(A("terminal", "depth"), A("invocation", "terminal_depth")),
            Eq(A("action_request", "procedure_step_index"), A("terminal", "depth")),
            Eq(A("invocation", "verified_step_count"),
               {"type": "Minus", "a": A("terminal", "depth"), "b": L(1.0)}),
            Or(Eq(A("candidate", "grounding_status"), L("first_action_grounded")),
               Eq(A("candidate", "grounding_status"), L("ungrounded"))),
            Not(Exists(N("candidate", "produced_procedure"), "existing_procedure", L(True))),
        ),
        "effects": [["add_node_if_absent", "procedure", "ProcedureDefinition", {
                        "procedure_id": T(procedure_id), "version_id": T(version_id),
                        "status": "candidate", "candidate_id": T(A("candidate", "path_identity")),
                        "source_model_id": T(A("revision", "model_id")),
                        "source_task_id": T(A("revision", "request_id")),
                        "owner_id": T(A("revision", "owner_id")),
                        "model_epoch": T(A("revision", "model_epoch")),
                        "frame_epoch": T(A("revision", "manifold_epoch")),
                        "source_goal_id": T(A("revision", "goal_id")),
                        "source_goal_state_key": T(A("goal_state", "state_key")),
                        "source_goal_outcome_invariant_id": T(
                            grounded_goal_invariant_id("goal_state")),
                        "source_epoch": T(A("revision", "source_epoch")),
                        "step_count": T(A("terminal", "depth")),
                        "entry_state_key": T(IndexAt(
                            IndexAt(IndexAt(role_program_term, L(0)), L(3)), L(1))),
                        "goal_state_key": T(A("action_request", "expected_state_key")),
                        "evidence_status": "whole_path_receipt_verified",
                        "feedback_chain_status": "verified",
                        "program_term": T(program_term),
                        "role_program_term": T(role_program_term),
                        "generalization_status": "unassessed",
                        "provenance": "receipt_verified_planner_path"}],
                    ["add_edge", "agent", "has_procedure_definition", "procedure", {}],
                    ["add_edge", "candidate", "produced_procedure", "procedure", {}],
                    ["del_edge", "invocation", "has_pending_action", "action_request"],
                    ["set_attr", "candidate", "grounding_status", "whole_path_grounded"],
                    ["set_attr", "candidate", "whole_path_status", "receipt_chain_verified"],
                    ["set_attr", "invocation", "status", "completed"],
                    ["set_attr", "invocation", "verified_step_count", T(A("terminal", "depth"))]],
    }


def link_procedure_to_grounded_capability_outcome_rule():
    return {
        "name": "ica_link_acquired_procedure_to_grounded_capability_outcome",
        "area": AREA, "order": 7, "latency_class": "hard_realtime", "batch": False,
        "match": [["planner_request", "has_goal_state", "goal_state"],
                  ["goal_state", "describes_capability_outcome", "outcome"],
                  ["outcome", "preserves_capability_invariant", "invariant"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "produced_procedure", "procedure"]],
        "where": And(
            Eq(A("procedure", "provenance"), L("receipt_verified_planner_path")),
            Eq(A("procedure", "source_goal_outcome_invariant_id"),
               A("invariant", "invariant_id")),
            Not(Exists(N("procedure", "implements_capability_invariant"),
                       "existing", Eq(V("existing"), V("invariant")))),
        ),
        "effects": [
            ["add_edge", "procedure", "implements_capability_invariant", "invariant", {}],
            ["add_edge", "procedure", "derived_from_capability_outcome", "outcome", {}],
        ],
    }


def extract_verified_procedure_step_rule():
    path_transition = IndexAt(NeighboursOf(V("arrival"), "via_transition"), L(0))
    source_frontier = IndexAt(NeighboursOf(V("arrival"), "from_frontier"), L(0))
    return {
        "name": "ica_extract_only_receipt_verified_procedure_steps", "area": AREA,
        "order": 8, "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_imagined_arbitration_policy", "policy"],
                  ["planner_request", "has_imagined_plan_candidate", "candidate"],
                  ["candidate", "produced_procedure", "procedure"],
                  ["candidate", "has_system_two_decision_revision", "revision"],
                  ["revision", "has_action_request", "action_request"],
                  ["action_request", "has_action_authorization", "authorization"],
                  ["action_request", "has_path_arrival", "arrival"]],
        "where": And(
            Eq(A("policy", "enabled"), L(1.0)),
            Eq(A("candidate", "whole_path_status"), L("receipt_chain_verified")),
            Eq(A("procedure", "status"), L("candidate")),
            Eq(A("action_request", "status"), L("emitted")),
            Eq(A("action_request", "candidate_provenance"), L("imagined")),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action_request", "request_id")),
            Eq(A("authorization", "action_key"), A("action_request", "action_key")),
            Eq(A("authorization", "sink_route"), A("action_request", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action_request", "source_epoch")),
            Not(Exists(N("procedure", "has_procedure_step"), "known_step",
                        Eq(A("known_step", "step_index"),
                           A("action_request", "procedure_step_index")))),
        ),
        "effects": [["add_node_if_absent", "step", "ProcedureStep", {
                        "step_index": T(A("action_request", "procedure_step_index")),
                        "operation_key": T(A("action_request", "action_key")),
                        "sink_route": T(A("action_request", "sink_route")),
                        "precondition_state_key": T(AttrOf(source_frontier, "state_key")),
                        "expected_state_key": T(A("action_request", "expected_state_key")),
                        "effect_duration": T(AttrOf(path_transition, "future_manifold_duration")),
                        "effect_values": T(AttrOf(path_transition, "future_manifold_values")),
                        "effect_times": T(AttrOf(path_transition, "future_manifold_times")),
                        "effect_widths": T(AttrOf(path_transition, "future_manifold_widths")),
                        "required_effort": T(AttrOf(path_transition, "future_manifold_effort")),
                        "intervention_unit": T(AttrOf(path_transition, "intervention_unit")),
                        "source_request_id": T(A("action_request", "request_id")),
                        "source_receipt_id": T(A("action_request", "sink_receipt_id")),
                        "source_epoch": T(A("action_request", "source_epoch")),
                        "binding_status": "source_local_verified"}],
                    ["add_edge", "procedure", "has_procedure_step", "step", {}],
                    ["add_edge", "step", "derived_from_action_request", "action_request", {}],
                    ["add_edge", "step", "realizes_path_arrival", "arrival", {}]],
    }


def Or(*xs): return {"type": "Or", "items": list(xs)}


def build_seed():
    return {
        "id": "imagined_candidate_arbitration", "version": "0.1.0",
        "self_load_only": True, "depends_on": [],
        "description": "Opt-in System-2 reopen and receipt-gated invocation of imagined path arrivals through G3 action requests.",
        "microtheory": {"name": AREA, "description": "Current-snapshot arbitration of imagined planner candidates."},
        "nodes": [{"local_id": 0, "type": "ImaginedArbitrationPolicy", "attrs": {
            "enabled": 0.0, "current_source_epoch": -1.0,
            "current_model_id": "", "current_model_epoch": -1.0,
            "current_goal_id": "", "current_goal_epoch": -1.0,
            "current_manifold_id": "", "current_manifold_epoch": -1.0,
        }}],
        "edges": [{"src": {"role": "agent_root"}, "type": "has_imagined_arbitration_policy",
                   "tgt": {"local": 0}, "attrs": {}}],
        "productions": [{
            "provenance": f"{AREA}:{edge}:{src}:{tgt}",
            "src": {"type": src, "var": "src"}, "edge_type": edge,
            "tgt": {"type": tgt, "var": "tgt"},
        } for src, edge, tgt in [
            ("Agent", "has_imagined_arbitration_policy", "ImaginedArbitrationPolicy"),
            ("Agent", "has_action_request", "ActionRequest"),
            ("Agent", "has_reflex", "Reflex"),
            ("Agent", "has_cognition_plan_request", "CognitionPlanRequest"),
            ("CognitionPlanRequest", "has_imagined_plan_candidate", "ImaginedPlanCandidate"),
            ("CognitionPlanRequest", "has_dual_process_context", "DualProcessContext"),
            ("DualProcessContext", "has_system_two_escalation", "SystemTwoEscalation"),
            ("Agent", "has_cognition_manifold_policy", "CognitionManifoldPolicy"),
            ("Agent", "has_cognition_manifold_episode", "CognitionManifoldEpisode"),
            ("ImaginedPlanCandidate", "has_terminal_path_arrival", "CognitionPlanPathArrival"),
            ("CognitionPlanPathArrival", "parent_path_arrival", "CognitionPlanPathArrival"),
            ("CognitionPlanPathArrival", "via_transition", "CognitionPlanTransition"),
            ("CognitionPlanRequest", "has_system_two_decision_revision", "SystemTwoDecisionRevision"),
            ("DualProcessContext", "has_system_two_decision_revision", "SystemTwoDecisionRevision"),
            ("ImaginedPlanCandidate", "has_system_two_decision_revision", "SystemTwoDecisionRevision"),
            ("SystemTwoDecisionRevision", "has_action_request", "ActionRequest"),
            ("ActionRequest", "has_action_authorization", "ActionAuthorization"),
            ("ActionRequest", "has_action_observation", "ImaginedActionObservation"),
            ("ImaginedPlanCandidate", "has_candidate_path_arrival", "CognitionPlanPathArrival"),
            ("ImaginedPlanCandidate", "has_procedure_invocation", "ProcedureInvocation"),
            ("ProcedureInvocation", "invokes_candidate", "ImaginedPlanCandidate"),
            ("ProcedureInvocation", "has_terminal_path_arrival", "CognitionPlanPathArrival"),
            ("ProcedureInvocation", "current_path_arrival", "CognitionPlanPathArrival"),
            ("ProcedureInvocation", "has_pending_action", "ActionRequest"),
            ("ActionRequest", "has_procedure_invocation", "ProcedureInvocation"),
            ("ActionRequest", "has_path_arrival", "CognitionPlanPathArrival"),
            ("ActionRequest", "has_parent_action_receipt", "ImaginedActionObservation"),
            ("Agent", "has_procedure_definition", "ProcedureDefinition"),
            ("ImaginedPlanCandidate", "produced_procedure", "ProcedureDefinition"),
            ("ProcedureDefinition", "has_procedure_step", "ProcedureStep"),
            ("ProcedureDefinition", "implements_capability_invariant", "CapabilityInvariant"),
            ("ProcedureDefinition", "derived_from_capability_outcome", "CapabilityOutcome"),
            ("ProcedureStep", "derived_from_action_request", "ActionRequest"),
            ("ProcedureStep", "realizes_path_arrival", "CognitionPlanPathArrival"),
        ]],
        "rules": [cancel_stale_unopened_candidate_rule(), block_candidate_without_unique_reflex_rule(), reopen_rule(),
                  cancel_stale_authorization_rule(),
                  revoke_stale_authorization_rule(), ground_only_after_observation_rule(),
                  *candidate_path_closure_rules(), initialize_procedure_invocation_rule(),
                  cancel_stale_procedure_invocation_rule(), halt_failed_procedure_step_rule(),
                  halt_invocation_without_unique_successor_reflex_rule(),
                  advance_procedure_invocation_rule(), qualify_complete_procedure_path_rule(),
                  link_procedure_to_grounded_capability_outcome_rule(),
                  extract_verified_procedure_step_rule()],
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build_seed(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
