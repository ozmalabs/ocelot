#!/usr/bin/env python3
"""Generate the opt-in graph-resident P5 bounded planner seed (E4.2)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from gen_capability_collapse_seed import A, And, Eq, Filter, Gte, Gt, L, N, Not, Plus, T, V, ZERO

OUT = ROOT / "seeds" / "cognition_planner.json"
AREA = "cognition_planner"


def Lt(a, b):
    return {"type": "Lt", "a": a, "b": b}


def Exists(source, var_name, predicate):
    return {"type": "Exists", "source": source, "var_name": var_name, "predicate": predicate}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Min(*items):
    return {"type": "Min", "items": list(items)}


def In(member, container):
    return {"type": "In", "member": member, "container": container}


def projection(episode, policy, source, field):
    return {"type": "FutureManifoldProjection", "episode": V(episode),
            "policy": V(policy), "source": V(source), "field": field}


def selection(episode, policy, candidates):
    feasible = Filter(candidates, "feasible_candidate",
                      Eq(A("feasible_candidate", "status"), L("feasible_path")))
    return {"type": "FutureManifoldSelection", "episode": V(episode),
            "policy": V(policy), "candidates": feasible,
            "field": "selected", "snapshot_field": "shape_snapshot"}


def Argmin(source, var_name, value, default=None):
    return {"type": "Argmin", "source": source, "var_name": var_name,
            "value": value, "default": default if default is not None else L(None)}


def Argmax(source, var_name, value, default=None):
    return {"type": "Argmax", "source": source, "var_name": var_name,
            "value": value, "default": default if default is not None else L(None)}


def IndexAt(sequence, index):
    return {"type": "IndexAt", "seq": sequence, "index": index}


def weighted_candidate_set(request):
    return Filter(
        N(request, "has_imagined_plan_candidate"), "weighted_candidate",
        Or(Eq(A("weighted_candidate", "status"), L("feasible_path")),
           Eq(A("weighted_candidate", "status"), L("proposal")),
           Eq(A("weighted_candidate", "status"),
              L("decision_weight_not_selected"))))


def ready_frontiers():
    return Filter(N("request", "has_frontier"), "ready_frontier",
                  Eq(A("ready_frontier", "status"), L("ready")))


def Or(*items):
    return {"type": "Or", "items": list(items)}


def production_specs():
    return [
        ("Agent", "has_cognition_planner_policy", "CognitionPlannerPolicy"),
        ("Agent", "has_cognition_plan_request", "CognitionPlanRequest"),
        ("Agent", "has_cognition_plan_transition", "CognitionPlanTransition"),
        ("Agent", "has_cognition_manifold_episode", "CognitionManifoldEpisode"),
        ("Agent", "has_cognition_manifold_policy", "CognitionManifoldPolicy"),
        ("Agent", "has_transition_hypothesis", "TransitionHypothesis"),
        ("Agent", "has_thinking_budget", "ThinkingBudget"),
        ("Agent", "has_network_mode_state", "NetworkModeState"),
        ("CognitionPlanRequest", "has_start_state", "CognitionPlanState"),
        ("CognitionPlanRequest", "has_goal_state", "CognitionPlanState"),
        ("CognitionPlanRequest", "has_decision_weight_profile",
         "CognitionDecisionWeightProfile"),
        ("CognitionPlanRequest", "has_model_start_state", "BeliefState"),
        ("CognitionPlanRequest", "has_model_start_state", "PredictedBeliefState"),
        ("CognitionPlanRequest", "has_model_goal_state", "PredictedBeliefState"),
        ("CognitionPlanState", "represents_model_state", "BeliefState"),
        ("CognitionPlanState", "represents_model_state", "PredictedBeliefState"),
        ("PredictedBeliefState", "predicted_from_belief", "BeliefState"),
        ("PredictedBeliefState", "predicted_from_belief", "PredictedBeliefState"),
        ("PredictedBeliefState", "generated_by_transition", "TransitionHypothesis"),
        ("CognitionManifoldEpisode", "has_cognition_manifold_candidate", "CognitionManifoldCandidate"),
        ("CognitionManifoldCandidate", "projects_transition", "TransitionHypothesis"),
        ("CognitionManifoldCandidate", "projects_predicted_state", "PredictedBeliefState"),
        ("CognitionManifoldCandidate", "has_feasibility_receipt", "CognitionManifoldFeasibilityReceipt"),
        ("CognitionPlanState", "has_feasibility_receipt", "CognitionManifoldFeasibilityReceipt"),
        ("CognitionPlanTransition", "has_feasibility_receipt", "CognitionManifoldFeasibilityReceipt"),
        ("CognitionPlanRequest", "has_frontier", "CognitionPlanFrontier"),
        ("CognitionPlanFrontier", "has_parent_frontier", "CognitionPlanFrontier"),
        ("CognitionPlanFrontier", "uses_transition", "CognitionPlanTransition"),
        ("CognitionPlanFrontier", "has_path_arrival", "CognitionPlanPathArrival"),
        ("CognitionPlanRequest", "has_path_arrival", "CognitionPlanPathArrival"),
        ("CognitionPlanPathArrival", "from_frontier", "CognitionPlanFrontier"),
        ("CognitionPlanPathArrival", "parent_path_arrival", "CognitionPlanPathArrival"),
        ("CognitionPlanPathArrival", "via_transition", "CognitionPlanTransition"),
        ("CognitionPlanPathArrival", "to_frontier", "CognitionPlanFrontier"),
        ("ImaginedPlanCandidate", "has_terminal_path_arrival", "CognitionPlanPathArrival"),
        ("CognitionPlanFrontier", "has_expansion_budget_request", "ThinkingBudgetRequest"),
        ("CognitionPlanFrontier", "expands_from_state", "CognitionPlanState"),
        ("CognitionPlanFrontier", "reaches_state", "CognitionPlanState"),
        ("ThinkingBudgetRequest", "draws_on_thinking_budget", "ThinkingBudget"),
        ("CognitionPlanRequest", "has_imagined_plan_candidate", "ImaginedPlanCandidate"),
        ("ImaginedPlanCandidate", "derived_from_frontier", "CognitionPlanFrontier"),
        ("ImaginedPlanCandidate", "via_transition", "CognitionPlanTransition"),
    ]


def productions():
    return [{"provenance": f"seed:cognition_planner:{edge}:{src}:{tgt}",
             "src": {"type": src, "var": "src"}, "edge_type": edge,
             "tgt": {"type": tgt, "var": "tgt"}}
            for src, edge, tgt in production_specs()]


def verified_receipt(receipt, request, transition=None, state=None):
    checks = [
        Eq(A(receipt, "status"), L("verified")),
        Eq(A(receipt, "verifier_kind"), L("native_future_manifold_projection")),
        Eq(A(receipt, "model_id"), A(request, "model_id")),
        Eq(A(receipt, "model_epoch"), A(request, "model_epoch")),
        Gte(A(receipt, "horizon"),
            A(transition, "future_manifold_duration") if transition else L(1.0)),
        Eq(A(receipt, "projection_loss"), ZERO),
        Eq(A(receipt, "projection_information_loss"), ZERO),
    ]
    if transition:
        checks.extend([
            Eq(A(receipt, "transition_id"), A(transition, "transition_id")),
            Eq(A(transition, "model_id"), A(request, "model_id")),
        ])
    if state:
        checks.extend([
            Eq(A(receipt, "projection_version"), A(state, "projection_version")),
            Eq(A(state, "model_id"), A(request, "model_id")),
        ])
    return And(*checks)


def state_has_verified_projection(state, request):
    return Exists(N(state, "has_feasibility_receipt"), "projection_receipt",
                  verified_receipt("projection_receipt", request, state=state))




def terminalize_prebind_stale_request_rule():
    stale = Or(
        Not(Eq(A("request", "source_epoch"), A("mode", "epoch"))),
        Not(Eq(A("request", "model_epoch"), A("policy", "current_model_epoch"))),
        Not(Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch"))),
        Not(Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch"))),
        Not(Eq(A("request", "model_id"), A("policy", "current_model_id"))),
        Not(Eq(A("request", "goal_id"), A("policy", "current_goal_id"))),
        Not(Eq(A("request", "manifold_id"), A("policy", "current_manifold_id"))),
    )
    return {
        "name": "cp_cancel_prebind_stale_request", "area": AREA, "order": 16,
        "latency_class": "hard_realtime", "batch": True,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_network_mode_state", "mode"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("pending")),
                      Not(Gt(A("mode", "epoch"), A("request", "deadline_epoch"))),
                      stale),
        "effects": [["set_attr", "request", "status", "model_stale"],
                    ["set_attr", "request", "terminal_reason", "planning_epoch_changed"]],
    }


def bind_model_start_state_rule():
    return {
        "name": "cp_bind_model_start_state", "area": AREA, "order": 17,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_network_mode_state", "mode"],
                  ["request", "has_model_start_state", "model_start"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("pending")),
                      Eq(A("request", "source_epoch"), A("mode", "epoch")),
                      Eq(A("request", "model_epoch"), A("policy", "current_model_epoch")),
                      Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch")),
                      Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch")),
                      Eq(A("request", "model_id"), A("policy", "current_model_id")),
                      Eq(A("request", "goal_id"), A("policy", "current_goal_id")),
                      Eq(A("request", "manifold_id"), A("policy", "current_manifold_id")),
                      Eq({"type": "Count", "source": N("request", "has_start_state")}, ZERO)),
        "effects": [
            ["add_node", "start", "CognitionPlanState", {
                "state_key": T(V("model_start")),
                "owner_id": T(A("request", "owner_id")),
                "model_id": T(A("request", "model_id")),
                "model_epoch": T(A("request", "model_epoch")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "uncertainty": T(A("model_start", "uncertainty")),
            }],
            ["add_edge", "request", "has_start_state", "start", {}],
            ["add_edge", "start", "represents_model_state", "model_start", {}],
            ["set_attr", "request", "start_state_id", T(V("model_start"))],
        ],
    }


def bind_model_goal_state_rule():
    return {
        "name": "cp_bind_model_goal_state", "area": AREA, "order": 18,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_cognition_manifold_episode", "episode"],
                  ["request", "has_model_goal_state", "model_goal"],
                  ["episode", "has_cognition_manifold_candidate", "candidate"],
                  ["candidate", "projects_predicted_state", "model_goal"],
                  ["candidate", "projects_transition", "model_transition"],
                  ["candidate", "has_feasibility_receipt", "receipt"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("pending")),
                      Eq(A("candidate", "status"), L("audited")),
                      Eq(A("request", "model_epoch"), A("policy", "current_model_epoch")),
                      Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch")),
                      Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch")),
                      Eq(A("request", "model_id"), A("policy", "current_model_id")),
                      Eq(A("request", "goal_id"), A("policy", "current_goal_id")),
                      Eq(A("request", "manifold_id"), A("policy", "current_manifold_id")),
                      verified_receipt("receipt", "request", "model_transition", "candidate"),
                      Eq({"type": "Count", "source": N("request", "has_goal_state")}, ZERO)),
        "effects": [
            ["add_node", "goal", "CognitionPlanState", {
                "state_key": T(V("model_goal")),
                "owner_id": T(A("request", "owner_id")),
                "model_id": T(A("request", "model_id")),
                "model_epoch": T(A("request", "model_epoch")),
                "goal_id": T(A("request", "goal_id")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "projection_version": T(A("candidate", "projection_version")),
                "uncertainty": T(A("model_goal", "uncertainty")),
            }],
            ["add_edge", "request", "has_goal_state", "goal", {}],
            ["add_edge", "goal", "represents_model_state", "model_goal", {}],
            ["add_edge", "goal", "has_feasibility_receipt", "receipt", {}],
        ],
    }


def adapt_native_model_transition_rule():
    known = Exists(
        N("agent", "has_cognition_plan_transition"), "known_transition",
        And(Eq(A("known_transition", "transition_id"), A("model_transition", "transition_id")),
            Eq(A("known_transition", "source_state_key"), V("model_source")),
            Eq(A("known_transition", "model_id"), A("request", "model_id")),
            Eq(A("known_transition", "model_epoch"), A("request", "model_epoch")),
            Eq(A("known_transition", "owner_id"), A("request", "owner_id")),
            Eq(A("known_transition", "goal_id"), A("request", "goal_id")),
            Eq(A("known_transition", "goal_epoch"), A("request", "goal_epoch")),
            Eq(A("known_transition", "manifold_id"), A("request", "manifold_id")),
            Eq(A("known_transition", "manifold_epoch"), A("request", "manifold_epoch"))),
    )
    return {
        "name": "cp_adapt_verified_native_model_transition", "area": AREA, "order": 21,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_cognition_manifold_episode", "episode"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "expands_from_state", "source_plan_state"],
                  ["source_plan_state", "represents_model_state", "model_source"],
                  ["episode", "has_cognition_manifold_candidate", "candidate"],
                  ["candidate", "projects_transition", "model_transition"],
                  ["candidate", "projects_predicted_state", "model_successor"],
                  ["candidate", "has_feasibility_receipt", "receipt"],
                  ["model_successor", "predicted_from_belief", "model_source"],
                  ["model_successor", "generated_by_transition", "model_transition"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Or(Eq(A("frontier", "status"), L("ready")),
                         Eq(A("frontier", "status"), L("candidate"))),
                      Eq(A("candidate", "status"), L("audited")),
                      Eq(A("request", "model_id"), A("policy", "current_model_id")),
                      Eq(A("request", "model_epoch"), A("policy", "current_model_epoch")),
                      Eq(A("request", "goal_id"), A("policy", "current_goal_id")),
                      Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch")),
                      Eq(A("request", "manifold_id"), A("policy", "current_manifold_id")),
                      Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch")),
                      Eq(A("model_transition", "model_id"), A("request", "model_id")),
                      Eq(A("model_transition", "model_epoch"), A("request", "model_epoch")),
                      verified_receipt("receipt", "request", "model_transition", "candidate"),
                      Not(known)),
        "effects": [
            ["add_node", "successor", "CognitionPlanState", {
                "state_key": T(V("model_successor")),
                "owner_id": T(A("request", "owner_id")),
                "model_id": T(A("request", "model_id")),
                "model_epoch": T(A("request", "model_epoch")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "projection_version": T(A("candidate", "projection_version")),
                "uncertainty": T(A("model_successor", "uncertainty")),
            }],
            ["add_edge", "successor", "represents_model_state", "model_successor", {}],
            ["add_edge", "successor", "has_feasibility_receipt", "receipt", {}],
            ["add_node", "planner_transition", "CognitionPlanTransition", {
                "transition_id": T(A("model_transition", "transition_id")),
                "source_state_key": T(V("model_source")),
                "action_key": T(A("model_transition", "action_kind")),
                "model_id": T(A("request", "model_id")),
                "model_epoch": T(A("request", "model_epoch")),
                "owner_id": T(A("request", "owner_id")),
                "goal_id": T(A("request", "goal_id")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "manifold_id": T(A("request", "manifold_id")),
                "manifold_epoch": T(A("request", "manifold_epoch")),
                "uncertainty": T(A("model_successor", "uncertainty")),
                "future_manifold_duration": T(A("model_transition", "future_manifold_duration")),
                "future_manifold_values": T(A("model_transition", "future_manifold_values")),
                "future_manifold_times": T(A("model_transition", "future_manifold_times")),
                "future_manifold_widths": T(A("model_transition", "future_manifold_widths")),
                "future_manifold_effort": T(A("model_transition", "future_manifold_effort")),
                "intervention_unit": T(A("model_transition", "intervention_unit")),
                "planner_relational_fact_signature": T(
                    A("model_transition", "planner_relational_fact_signature")),
                "planner_relational_consequence_signature": T(
                    A("model_transition", "planner_relational_consequence_signature")),
            }],
            ["add_edge", "agent", "has_cognition_plan_transition", "planner_transition", {}],
            ["add_edge", "planner_transition", "has_feasibility_receipt", "receipt", {}],
            ["add_edge", "planner_transition", "has_successor_state", "successor", {}],
        ],
    }



def terminalize_unbound_model_request_rule():
    missing = Or(Eq({"type": "Count", "source": N("request", "has_start_state")}, ZERO),
                 Eq({"type": "Count", "source": N("request", "has_goal_state")}, ZERO))
    return {
        "name": "cp_close_unbound_model_request", "area": AREA, "order": 19,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_network_mode_state", "mode"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("pending")),
                      Eq(A("request", "source_epoch"), A("mode", "epoch")),
                      Eq(A("request", "model_epoch"), A("policy", "current_model_epoch")),
                      Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch")),
                      Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch")),
                      missing),
        "effects": [["set_attr", "request", "status", "unknown"],
                    ["set_attr", "request", "terminal_reason", "missing_model_state_or_goal_projection"]],
    }


def terminalize_stale_request_rule():
    stale = Or(Eq(A("request", "source_epoch"), L(None)),
               Not(Eq(A("request", "source_epoch"), A("mode", "epoch"))),
               Not(Eq(A("request", "model_epoch"), A("policy", "current_model_epoch"))),
               Not(Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch"))),
               Not(Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch"))),
               Not(Eq(A("request", "model_epoch"), A("start", "model_epoch"))),
               Not(Eq(A("request", "goal_epoch"), A("goal", "goal_epoch"))),
               Not(Eq(A("request", "model_id"), A("policy", "current_model_id"))),
               Not(Eq(A("request", "goal_id"), A("policy", "current_goal_id"))),
               Not(Eq(A("request", "manifold_id"), A("policy", "current_manifold_id"))),
               Not(Eq(A("request", "owner_id"), A("start", "owner_id"))),
               Not(Eq(A("request", "owner_id"), A("goal", "owner_id"))),
               Not(Eq(A("request", "start_state_id"), A("start", "state_key"))))
    return {
        "name": "cp_cancel_stale_request", "area": AREA, "order": 19,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_start_state", "start"],
                  ["request", "has_goal_state", "goal"],
                  ["agent", "has_network_mode_state", "mode"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Or(Eq(A("request", "status"), L("pending")),
                         Eq(A("request", "status"), L("searching"))),
                      Not(Gt(A("mode", "epoch"), A("request", "deadline_epoch"))),
                      stale),
        "effects": [["set_attr", "request", "status", "model_stale"],
                    ["set_attr", "request", "terminal_reason", "planning_epoch_changed"]],
    }


def terminalize_deadline_rule():
    return {
        "name": "cp_cancel_expired_request", "area": AREA, "order": 9,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_network_mode_state", "mode"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Or(Eq(A("request", "status"), L("pending")),
                         Eq(A("request", "status"), L("searching"))),
                      Gt(A("mode", "epoch"), A("request", "deadline_epoch"))),
        "effects": [["set_attr", "request", "status", "exhausted"],
                    ["set_attr", "request", "terminal_reason", "deadline_exceeded"]],
    }



def root_rule():
    return {
        "name": "cp_materialize_root_frontier", "area": AREA, "order": 20,
        "latency_class": "soft_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_start_state", "start"],
                  ["request", "has_goal_state", "goal"],
                  ["agent", "has_network_mode_state", "mode"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("pending")),
                      Eq(A("request", "source_epoch"), A("mode", "epoch")),
                      Eq(A("request", "model_epoch"), A("start", "model_epoch")),
                      Eq(A("request", "goal_epoch"), A("goal", "goal_epoch")),
                      Eq(A("request", "model_epoch"), A("policy", "current_model_epoch")),
                      Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch")),
                      Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch")),
                      Eq(A("request", "model_id"), A("policy", "current_model_id")),
                      Eq(A("request", "goal_id"), A("policy", "current_goal_id")),
                      Eq(A("request", "manifold_id"), A("policy", "current_manifold_id")),
                      Eq(A("request", "goal_id"), A("goal", "goal_id")),
                      Eq(A("request", "owner_id"), A("start", "owner_id")),
                      Eq(A("request", "owner_id"), A("goal", "owner_id")),
                      Eq(A("request", "start_state_id"), A("start", "state_key")),
                      Eq({"type": "Count", "source": N("request", "has_frontier")}, ZERO)),
        "effects": [
            ["add_node", "frontier", "CognitionPlanFrontier", {
                "status": "ready", "expanded_counted": 0.0,
                "candidate_emitted": 0.0, "depth": 0.0, "rank": 0.0,
                "state_key": T(A("start", "state_key")),
                "model_epoch": T(A("request", "model_epoch")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "manifold_epoch": T(A("request", "manifold_epoch")),
                "source_epoch": T(A("request", "source_epoch")),
                "goal_state_key": T(A("goal", "state_key")),
                "uncertainty": T(A("start", "uncertainty")),
            }],
            ["add_edge", "request", "has_frontier", "frontier", {}],
            ["add_edge", "frontier", "expands_from_state", "start", {}],
            ["add_node", "origin", "CognitionPlanPathArrival", {
                "status": "current", "path_kind": "origin", "depth": 0.0,
                "path_identity": "",
                "path_program": [],
                "planner_relational_projection_trace": [],
                "candidate_emitted": 0.0,
                "model_epoch": T(A("request", "model_epoch")),
                "source_epoch": T(A("request", "source_epoch")),
            }],
            ["add_edge", "request", "has_path_arrival", "origin", {}],
            ["add_edge", "frontier", "has_path_arrival", "origin", {}],
            ["add_edge", "origin", "to_frontier", "frontier", {}],
            ["set_attr", "request", "status", "searching"],
            ["set_attr", "request", "path_arrival_limit", T(Min(A("policy", "maximum_path_arrivals"), L(4096.0)))],
            ["set_attr", "request", "goal_state_key", T(A("goal", "state_key"))],
            ["set_attr", "request", "expanded_count", 0.0],
            ["set_attr", "request", "search_complete", 0.0],
        ],
    }


def budget_request_rule():
    return {
        "name": "cp_request_expansion_budget", "area": AREA, "order": 21,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["agent", "has_thinking_budget", "budget"],
                  ["agent", "has_network_mode_state", "mode"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("frontier", "source_epoch"), A("mode", "epoch")),
                      Lt(A("frontier", "depth"), Min(A("request", "depth_limit"), A("policy", "maximum_depth"))),
                      Lt(A("request", "expanded_count"), Min(A("request", "expansion_limit"), A("policy", "maximum_expansions"))),
                      Lt({"type": "Count", "source": N("request", "has_path_arrival")},
                         A("request", "path_arrival_limit")),
                      Eq(V("frontier"), Argmin(ready_frontiers(), "ranked_frontier",
                                                A("ranked_frontier", "rank"), default=L(None))),
                      Eq({"type": "Count", "source": N("frontier", "has_expansion_budget_request")}, ZERO)),
        "effects": [
            ["add_node", "budget_req", "ThinkingBudgetRequest", {
                "status": "pending", "requester_kind": "cognition_planner",
                "cost": T(A("policy", "expansion_cost")),
                "source_epoch": T(A("mode", "epoch")),
                "deadline_epoch": T(A("request", "deadline_epoch")),
                "request_id": T(A("frontier", "state_key")),
            }],
            ["add_edge", "frontier", "has_expansion_budget_request", "budget_req", {}],
            ["add_edge", "budget_req", "draws_on_thinking_budget", "budget", {}],
        ],
    }


def expand_rule():
    duplicate_state = Exists(
        N("request", "has_frontier"), "seen",
        And(Eq(A("seen", "state_key"), A("successor", "state_key")),
            Eq(A("seen", "model_epoch"), A("request", "model_epoch")),
            Eq(A("seen", "goal_epoch"), A("request", "goal_epoch"))),
    )
    return {
        "name": "cp_expand_funded_frontier", "area": AREA, "order": 22,
        "latency_class": "soft_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "has_expansion_budget_request", "budget_req"],
                  ["agent", "has_cognition_plan_transition", "transition"],
                  ["transition", "has_feasibility_receipt", "receipt"],
                  ["transition", "has_successor_state", "successor"],
                  ["successor", "has_feasibility_receipt", "receipt"],
                  ["frontier", "expands_from_state", "source"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("budget_req", "status"), L("approved")),
                      Eq(V("frontier"), Argmin(ready_frontiers(), "ranked_frontier",
                                                A("ranked_frontier", "rank"), default=L(None))),
                      Eq(A("source", "state_key"), A("transition", "source_state_key")),
                      Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                      verified_receipt("receipt", "request", "transition", "successor"),
                      Eq(A("successor", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("request", "model_epoch"), A("policy", "current_model_epoch")),
                      Eq(A("request", "goal_epoch"), A("policy", "current_goal_epoch")),
                      Eq(A("request", "manifold_epoch"), A("policy", "current_manifold_epoch")),
                      Eq(A("request", "model_id"), A("policy", "current_model_id")),
                      Eq(A("request", "goal_id"), A("policy", "current_goal_id")),
                      Eq(A("request", "manifold_id"), A("policy", "current_manifold_id")),
                      Lt(A("frontier", "depth"), Min(A("request", "depth_limit"), A("policy", "maximum_depth"))),
                      Lt(A("request", "expanded_count"), Min(A("request", "expansion_limit"), A("policy", "maximum_expansions"))),
                      Not(duplicate_state)),
        "effects": [
            ["add_node", "child", "CognitionPlanFrontier", {
                "status": "ready", "expanded_counted": 0.0,
                "candidate_emitted": 0.0,
                "depth": T(Plus(A("frontier", "depth"), L(1.0))),
                "rank": T(Plus(A("request", "expanded_count"), L(1.0))),
                "state_key": T(A("successor", "state_key")),
                "model_epoch": T(A("request", "model_epoch")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "manifold_epoch": T(A("request", "manifold_epoch")),
                "source_epoch": T(A("request", "source_epoch")),
                "goal_state_key": T(A("frontier", "goal_state_key")),
                "uncertainty": T(A("successor", "uncertainty")),
            }],
            ["add_edge", "request", "has_frontier", "child", {}],
            ["add_edge", "child", "has_parent_frontier", "frontier", {}],
            ["add_edge", "child", "uses_transition", "transition", {}],
            ["add_edge", "child", "expands_from_state", "successor", {}],
            ["set_attr", "frontier", "status", "expanded"],
            ["set_attr", "frontier", "expanded_epoch", T(A("budget_req", "debited_epoch"))],
        ],
    }


def preserve_duplicate_state_path_rule():
    known_arrival = Exists(
        N("existing", "has_parent_frontier"), "known_parent",
        And(Eq(V("known_parent"), V("frontier")),
            Exists(N("existing", "uses_transition"), "known_transition",
                   Eq(V("known_transition"), V("transition")))),
    )
    return {
        "name": "cp_preserve_duplicate_state_path", "area": AREA, "order": 22,
        "latency_class": "soft_realtime", "batch": True,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["request", "has_frontier", "existing"],
                  ["frontier", "has_expansion_budget_request", "budget_req"],
                  ["frontier", "expands_from_state", "source"],
                  ["agent", "has_cognition_plan_transition", "transition"],
                  ["transition", "has_feasibility_receipt", "receipt"],
                  ["transition", "has_successor_state", "successor"],
                  ["successor", "has_feasibility_receipt", "receipt"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Or(Eq(A("frontier", "status"), L("ready")),
                         Eq(A("frontier", "status"), L("expanded")),
                         Eq(A("frontier", "status"), L("candidate")),
                         Eq(A("frontier", "status"), L("terminal"))),
                      Eq(A("budget_req", "status"), L("approved")),
                      Eq(A("source", "state_key"), A("transition", "source_state_key")),
                      Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                      verified_receipt("receipt", "request", "transition", "successor"),
                      Eq(A("successor", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("existing", "state_key"), A("successor", "state_key")),
                      Eq(A("existing", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("existing", "goal_epoch"), A("request", "goal_epoch")),
                      Not(Eq(V("existing"), V("frontier"))),
                      Not(known_arrival)),
        "effects": [
            ["add_edge", "existing", "has_parent_frontier", "frontier", {}],
            ["add_edge", "existing", "uses_transition", "transition", {}],
        ],
    }


def materialize_path_arrival_rule():
    known_arrival = Exists(
        N("destination", "has_path_arrival"), "known_arrival",
        And(Exists(N("known_arrival", "parent_path_arrival"), "known_parent",
                   Eq(V("known_parent"), V("parent_arrival"))),
            Exists(N("known_arrival", "via_transition"), "known_transition",
                   Eq(V("known_transition"), V("transition"))),
            Exists(N("known_arrival", "to_frontier"), "known_destination",
                   Eq(V("known_destination"), V("destination")))),
    )
    return {
        "name": "cp_materialize_complete_path_arrival", "area": AREA, "order": 22,
        "latency_class": "soft_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["request", "has_path_arrival", "parent_arrival"],
                  ["parent_arrival", "to_frontier", "frontier"],
                  ["request", "has_frontier", "destination"],
                  ["destination", "has_parent_frontier", "frontier"],
                  ["destination", "uses_transition", "transition"],
                  ["agent", "has_cognition_plan_transition", "transition"],
                  ["transition", "has_successor_state", "successor"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Or(Eq(A("frontier", "status"), L("expanded")),
                         Eq(A("frontier", "status"), L("candidate")),
                         Eq(A("frontier", "status"), L("terminal"))),
                      Or(Eq(A("parent_arrival", "path_kind"), L("origin")),
                         Eq(A("parent_arrival", "path_kind"), L("step"))),
                      Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("transition", "source_state_key"), A("frontier", "state_key")),
                      Eq(A("successor", "state_key"), A("destination", "state_key")),
                      Eq(A("destination", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("destination", "goal_epoch"), A("request", "goal_epoch")),
                      Eq(A("parent_arrival", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("parent_arrival", "source_epoch"), A("request", "source_epoch")),
                      Eq(A("parent_arrival", "depth"), A("frontier", "depth")),
                      Or(Not(Eq(A("policy", "single_path_per_state"), L(1.0))),
                         Eq({"type": "Count", "source": N("destination", "has_path_arrival")}, ZERO)),
                      Lt({"type": "Count", "source": N("request", "has_path_arrival")},
                         A("request", "path_arrival_limit")),
                      Not(known_arrival)),
        "effects": [
            ["add_node", "arrival", "CognitionPlanPathArrival", {
                "status": "current", "model_epoch": T(A("request", "model_epoch")),
                "source_epoch": T(A("request", "source_epoch")),
                "path_program": T({"type": "Append",
                    "seq": A("parent_arrival", "path_program"),
                    "item": {"type": "Vec", "items": [
                        L("step"),
                        {"type": "Minus", "a": A("destination", "depth"), "b": L(1)},
                        A("transition", "action_key"),
                        A("transition", "source_state_key"),
                        A("destination", "state_key"),
                        A("transition", "future_manifold_duration"),
                        A("transition", "future_manifold_values"),
                        A("transition", "future_manifold_effort"),
                        A("transition", "future_manifold_times"),
                        A("transition", "future_manifold_widths"),
                        A("transition", "intervention_unit"),
                    ]}}),
                "planner_relational_projection_trace": T({"type": "Append",
                    "seq": A("parent_arrival", "planner_relational_projection_trace"),
                    "item": {"type": "Vec", "items": [
                        A("transition", "planner_relational_fact_signature"),
                        A("transition", "planner_relational_consequence_signature"),
                    ]}}),
                "terminal_decision_value_vector": T(
                    A("transition", "decision_value_vector")),
                "action_key": T(A("transition", "action_key")),
                "root_action_key": T(A("transition", "action_key")),
                "root_successor_state_key": T(A("destination", "state_key")),
                "path_identity": T({"type": "StringConcat", "parts": [
                    A("parent_arrival", "path_identity"), L("/"),
                    A("transition", "action_key")]}),
                "path_kind": "step", "depth": T(A("destination", "depth")),
                "candidate_emitted": 0.0,
                "intervention_unit": T(A("request", "intervention_unit")),
            }],
            ["add_edge", "destination", "has_path_arrival", "arrival", {}],
            ["add_edge", "request", "has_path_arrival", "arrival", {}],
            ["add_edge", "arrival", "from_frontier", "frontier", {}],
            ["add_edge", "arrival", "parent_path_arrival", "parent_arrival", {}],
            ["add_edge", "arrival", "via_transition", "transition", {}],
            ["add_edge", "arrival", "to_frontier", "destination", {}],
        ],
    }


def inherit_path_root_action_rule():
    return {
        "name": "cp_inherit_root_action_through_path", "area": AREA, "order": 23,
        "latency_class": "hard_realtime", "batch": True,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_path_arrival", "arrival"],
                  ["arrival", "parent_path_arrival", "parent"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("parent", "path_kind"), L("step")),
                      Or(Not(Eq(A("arrival", "root_action_key"), A("parent", "root_action_key"))),
                         Not(Eq(A("arrival", "root_successor_state_key"),
                                A("parent", "root_successor_state_key"))))),
        "effects": [["set_attr", "arrival", "root_action_key", T(A("parent", "root_action_key"))],
                    ["set_attr", "arrival", "root_successor_state_key",
                     T(A("parent", "root_successor_state_key"))]],
    }


def count_expansion_rule():
    return {
        "name": "cp_count_unique_expansion", "area": AREA, "order": 23,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("expanded")),
                      Eq(A("frontier", "expanded_counted"), ZERO)),
        "effects": [["set_attr", "frontier", "expanded_counted", 1.0],
                    ["set_attr", "request", "expanded_count", T(Plus(A("request", "expanded_count"), L(1.0))) ]],
    }


def solve_rule():
    return {
        "name": "cp_emit_imagined_plan_candidate", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": True,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_goal_state", "goal_state"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "has_path_arrival", "terminal_arrival"],
                  ["frontier", "expands_from_state", "state"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "state_key"), A("frontier", "goal_state_key")),
                      Or(Eq(A("frontier", "status"), L("ready")),
                         Eq(A("frontier", "status"), L("candidate"))),
                      Eq(A("terminal_arrival", "candidate_emitted"), ZERO),
                      Eq(A("terminal_arrival", "path_kind"), L("step")),
                      Eq(A("state", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("state", "goal_epoch"), A("request", "goal_epoch")),
                      state_has_verified_projection("state", "request"),
                      Eq(A("goal_state", "state_key"), A("request", "goal_state_key")),
                      Eq(A("goal_state", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("goal_state", "goal_epoch"), A("request", "goal_epoch")),
                      state_has_verified_projection("goal_state", "request")),
        "effects": [
            ["add_node", "candidate", "ImaginedPlanCandidate", {
                "status": "pending_path_projection", "projection_status": "pending",
                "provenance_kind": "imagined",
                "arbitration_consumed": 0.0,
                "observation_status": "not_observed", "grounding_status": "ungrounded",
                "decision_weight_profile_id": None,
                "decision_weight_signature": None,
                "weighted_decision_score": None,
                "decision_weight_scope": "none",
                "model_epoch": T(A("request", "model_epoch")),
                "source_epoch": T(A("request", "source_epoch")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "manifold_epoch": T(A("request", "manifold_epoch")),
                "intervention_unit": T(A("request", "intervention_unit")),
                "first_action_key": T(A("terminal_arrival", "root_action_key")),
                "first_successor_state_key": T(A("terminal_arrival", "root_successor_state_key")),
                "path_identity": T(A("terminal_arrival", "path_identity")),
                "planner_relational_projection_trace": T(
                    A("terminal_arrival", "planner_relational_projection_trace")),
                "terminal_decision_value_vector": T(
                    A("terminal_arrival", "terminal_decision_value_vector")),
            }],
            ["add_edge", "request", "has_imagined_plan_candidate", "candidate", {}],
            ["add_edge", "candidate", "derived_from_frontier", "frontier", {}],
            ["add_edge", "candidate", "has_terminal_path_arrival", "terminal_arrival", {}],
            ["set_attr", "terminal_arrival", "candidate_emitted", 1.0],
            ["set_attr", "frontier", "status", "candidate"],
        ],
    }


def emit_duplicate_goal_path_rule():
    seen_goal = Exists(N("request", "has_frontier"), "seen",
                       And(Eq(A("seen", "state_key"), A("successor", "state_key")),
                           Eq(A("seen", "model_epoch"), A("request", "model_epoch")),
                           Eq(A("seen", "goal_epoch"), A("request", "goal_epoch"))))
    return {
        "name": "cp_emit_duplicate_goal_path", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["request", "has_goal_state", "goal_state"],
                  ["frontier", "has_expansion_budget_request", "budget_req"],
                  ["transition", "has_feasibility_receipt", "receipt"],
                  ["frontier", "expands_from_state", "source"],
                  ["agent", "has_cognition_plan_transition", "transition"],
                  ["transition", "has_successor_state", "successor"],
                  ["successor", "has_feasibility_receipt", "receipt"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("budget_req", "status"), L("approved")),
                      Eq(A("source", "state_key"), A("transition", "source_state_key")),
                      Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("successor", "state_key"), A("frontier", "goal_state_key")),
                      verified_receipt("receipt", "request", "transition", "successor"),
                      Eq(A("successor", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("successor", "goal_epoch"), A("request", "goal_epoch")),
                      Eq(A("goal_state", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("goal_state", "goal_epoch"), A("request", "goal_epoch")),
                      Eq(A("goal_state", "state_key"), A("request", "goal_state_key")),
                      state_has_verified_projection("goal_state", "request"),
                      Not(Eq(A("transition", "goal_candidate_emitted"), L(1.0))),
                      seen_goal),
        "effects": [
            ["add_node", "candidate", "ImaginedPlanCandidate", {
                "status": "proposal", "provenance_kind": "imagined",
                "observation_status": "not_observed", "grounding_status": "ungrounded",
                "decision_weight_profile_id": None,
                "decision_weight_signature": None,
                "weighted_decision_score": None,
                "decision_weight_scope": "none",
                "model_epoch": T(A("request", "model_epoch")),
                "source_epoch": T(A("request", "source_epoch")),
                "goal_epoch": T(A("request", "goal_epoch")),
                "manifold_epoch": T(A("request", "manifold_epoch")),
                "path_kind": "alternate_goal_arrival",
                "planner_relational_projection_trace": T({"type": "Vec", "items": [
                    A("transition", "planner_relational_fact_signature"),
                    A("transition", "planner_relational_consequence_signature"),
                ]}),
            }],
            ["add_edge", "request", "has_imagined_plan_candidate", "candidate", {}],
            ["add_edge", "candidate", "derived_from_frontier", "frontier", {}],
            ["add_edge", "candidate", "via_transition", "transition", {}],
            ["set_attr", "transition", "goal_candidate_emitted", 1.0],
        ],
    }


def audit_path_projection_rule():
    return {
        "name": "cp_audit_complete_path_with_native_projector", "area": AREA, "order": 25,
        "latency_class": "hard_realtime", "batch": True,
        "match": [["agent", "has_cognition_planner_policy", "planner_policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_cognition_manifold_policy", "manifold_policy"],
                  ["agent", "has_cognition_manifold_episode", "episode"],
                  ["request", "has_imagined_plan_candidate", "candidate"]],
        "where": And(Eq(A("planner_policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("candidate", "status"), L("pending_path_projection")),
                      Eq(A("candidate", "model_epoch"), A("request", "model_epoch")),
                      Eq(A("candidate", "goal_epoch"), A("request", "goal_epoch")),
                      Eq(A("candidate", "manifold_epoch"), A("request", "manifold_epoch"))),
        "effects": [
            ["set_attr", "candidate", "projection_support", T(projection("episode", "manifold_policy", "candidate", "support"))],
            ["set_attr", "candidate", "projection_resolved", T(projection("episode", "manifold_policy", "candidate", "resolved"))],
            ["set_attr", "candidate", "projection_loss", T(projection("episode", "manifold_policy", "candidate", "loss"))],
            ["set_attr", "candidate", "projection_information_loss", T(projection("episode", "manifold_policy", "candidate", "information_loss"))],
            ["set_attr", "candidate", "projection_horizon", T(projection("episode", "manifold_policy", "candidate", "horizon"))],
            ["set_attr", "candidate", "projection_shape", T(projection("episode", "manifold_policy", "candidate", "shape_snapshot"))],
            ["set_attr", "candidate", "shape_snapshot", T(projection("episode", "manifold_policy", "candidate", "shape_snapshot"))],
            ["set_attr", "candidate", "intervention", T(projection("episode", "manifold_policy", "candidate", "path_intervention"))],
            ["set_attr", "candidate", "projection_status", "audited"],
        ],
    }


def classify_path_projection_rule(status, condition, order):
    return {
        "name": f"cp_classify_path_projection_{status}", "area": AREA, "order": order,
        "latency_class": "hard_realtime", "batch": True,
        "match": [["agent", "has_cognition_planner_policy", "planner_policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_imagined_plan_candidate", "candidate"]],
        "where": And(Eq(A("planner_policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("candidate", "status"), L("pending_path_projection")),
                      Eq(A("candidate", "projection_status"), L("audited")),
                      condition),
        "effects": [["set_attr", "candidate", "status", status],
                    *([ ["set_attr", "candidate", "projection_status", "feasible"] ]
                      if status == "feasible_path" else [])],
    }


def finalize_path_candidate_selection_rule():
    selection_result = selection("episode", "manifold_policy", N("request", "has_imagined_plan_candidate"))
    # Pareto selection may retain several candidates with identical declared
    # intervention and goal value. Resolve only that tie in the graph, using
    # the stable path identity already carried by each native arrival.
    selected_path = Argmin(selection_result, "selected_path",
                           A("selected_path", "path_identity"))
    return {
        "name": "cp_select_native_minimum_intervention_paths", "area": AREA, "order": 26.1,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "planner_policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["agent", "has_cognition_manifold_policy", "manifold_policy"],
                  ["agent", "has_cognition_manifold_episode", "episode"],
                  ["request", "has_imagined_plan_candidate", "candidate"]],
        "where": And(Eq(A("planner_policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("request", "search_complete"), L(1.0)),
                      Not(Exists(N("request", "has_decision_weight_profile"), "profile",
                                 Eq(A("profile", "status"), L("active")))),
                      Eq(A("candidate", "status"), L("feasible_path")),
                      In(V("candidate"), selection_result),
                      Or(Not(Eq(A("planner_policy", "singular_candidate_selection"), L(1.0))),
                         Eq(V("candidate"), selected_path))),
        "effects": [["set_attr", "candidate", "status", "proposal"]],
    }


def weighted_score_rule():
    candidates = Filter(N("request", "has_imagined_plan_candidate"), "scored_candidate",
                        Eq(A("scored_candidate", "status"), L("feasible_path")))
    score = Plus(
        {"type": "Times", "items": [
            IndexAt(A("profile", "weight_vector"), L(0)),
            IndexAt(A("candidate", "terminal_decision_value_vector"), L(0))]},
        {"type": "Times", "items": [
            IndexAt(A("profile", "weight_vector"), L(1)),
            IndexAt(A("candidate", "terminal_decision_value_vector"), L(1))]},
    )
    any_ties = {"type": "Count", "source": Filter(
        candidates, "tie_candidate",
        Exists(candidates, "other_candidate",
               And(Not(Eq(V("tie_candidate"), V("other_candidate"))),
                   Eq(A("tie_candidate", "weighted_decision_score"),
                      A("other_candidate", "weighted_decision_score")))))}
    return [
        {
            "name": "cp_abstain_weighted_missing_outcome", "area": AREA, "order": 26.01,
            "latency_class": "hard_realtime", "batch": False,
            "match": [["agent", "has_cognition_planner_policy", "policy"],
                      ["agent", "has_cognition_plan_request", "request"],
                      ["request", "has_decision_weight_profile", "profile"],
                      ["request", "has_imagined_plan_candidate", "candidate"]],
            "where": And(Eq(A("policy", "enabled"), L(1.0)),
                          Eq(A("request", "status"), L("searching")),
                          Eq(A("request", "search_complete"), L(1.0)),
                          Eq(A("profile", "status"), L("active")),
                          Eq(A("candidate", "status"), L("feasible_path")),
                          Not(Eq({"type": "Count",
                                  "source": A("candidate", "terminal_decision_value_vector")}, L(2)))),
            "effects": [["set_attr", "request", "status", "unknown"],
                        ["set_attr", "request", "terminal_reason",
                         "decision_weight_missing_outcome_values"]],
        },
        {
            "name": "cp_abstain_invalid_weight_profile", "area": AREA, "order": 26.01,
            "latency_class": "hard_realtime", "batch": False,
            "match": [["agent", "has_cognition_planner_policy", "policy"],
                      ["agent", "has_cognition_plan_request", "request"],
                      ["request", "has_decision_weight_profile", "profile"]],
            "where": And(Eq(A("policy", "enabled"), L(1.0)),
                          Eq(A("request", "status"), L("searching")),
                          Eq(A("request", "search_complete"), L(1.0)),
                          Eq(A("profile", "status"), L("active")),
                          Or(Not(Eq(A("profile", "profile_kind"), L("two_value_terminal_outcome"))),
                             Not(Eq({"type": "Count", "source": A("profile", "weight_vector")}, L(2))),
                             Not(Gte(IndexAt(A("profile", "weight_vector"), L(0)), ZERO)),
                             Not(Gte(IndexAt(A("profile", "weight_vector"), L(1)), ZERO)))),
            "effects": [["set_attr", "request", "status", "unknown"],
                        ["set_attr", "request", "terminal_reason",
                         "invalid_decision_weight_profile"]],
        },
        {
            "name": "cp_score_weighted_feasible_candidate", "area": AREA, "order": 26.0,
            "latency_class": "hard_realtime", "batch": True,
            "match": [["agent", "has_cognition_planner_policy", "policy"],
                      ["agent", "has_cognition_plan_request", "request"],
                      ["request", "has_decision_weight_profile", "profile"],
                      ["request", "has_imagined_plan_candidate", "candidate"]],
            "where": And(Eq(A("policy", "enabled"), L(1.0)),
                          Eq(A("request", "status"), L("searching")),
                          Eq(A("request", "search_complete"), L(1.0)),
                          Eq(A("profile", "status"), L("active")),
                          Eq(A("profile", "profile_kind"), L("two_value_terminal_outcome")),
                          Eq(A("candidate", "status"), L("feasible_path")),
                          Eq(A("candidate", "weighted_decision_score"), L(None)),
                          Eq({"type": "Count", "source": A("profile", "weight_vector")}, L(2)),
                          Gte(IndexAt(A("profile", "weight_vector"), L(0)), ZERO),
                          Gte(IndexAt(A("profile", "weight_vector"), L(1)), ZERO),
                          Eq({"type": "Count", "source": A("candidate", "terminal_decision_value_vector")}, L(2))),
            "effects": [["set_attr", "candidate", "decision_weight_profile_id",
                         T(A("profile", "profile_id"))],
                        ["set_attr", "candidate", "decision_weight_signature",
                         T(A("profile", "weight_signature"))],
                        ["set_attr", "candidate", "weighted_decision_score", T(score)],
                        ["set_attr", "candidate", "decision_weight_scope",
                         "candidate_terminal_outcome"]],
        },
        {
            "name": "cp_abstain_weighted_tie", "area": AREA, "order": 26.12,
            "latency_class": "hard_realtime", "batch": False,
            "match": [["agent", "has_cognition_planner_policy", "policy"],
                      ["agent", "has_cognition_plan_request", "request"],
                      ["request", "has_decision_weight_profile", "profile"]],
            "where": And(Eq(A("policy", "enabled"), L(1.0)),
                          Eq(A("request", "status"), L("searching")),
                          Eq(A("request", "search_complete"), L(1.0)),
                          Eq(A("profile", "status"), L("active")),
                          Eq(A("profile", "profile_kind"), L("two_value_terminal_outcome")),
                          Gt(any_ties, ZERO)),
            "effects": [["set_attr", "request", "status", "unknown"],
                        ["set_attr", "request", "terminal_reason", "decision_weight_tie_abstained"]],
        },
        {
            "name": "cp_select_weighted_feasible_candidate", "area": AREA, "order": 26.1,
            "latency_class": "hard_realtime", "batch": False,
            "match": [["agent", "has_cognition_planner_policy", "policy"],
                      ["agent", "has_cognition_plan_request", "request"],
                      ["request", "has_decision_weight_profile", "profile"],
                      ["request", "has_imagined_plan_candidate", "candidate"]],
            "where": And(Eq(A("policy", "enabled"), L(1.0)),
                          Eq(A("request", "status"), L("searching")),
                          Eq(A("request", "search_complete"), L(1.0)),
                          Eq(A("profile", "status"), L("active")),
                          Eq(A("profile", "profile_kind"), L("two_value_terminal_outcome")),
                          Eq(A("candidate", "status"), L("feasible_path")),
                          Eq(V("candidate"),
                             Argmax(weighted_candidate_set("request"), "winner",
                                    A("winner", "weighted_decision_score"))),
                          Eq({"type": "Count", "source": Filter(
                              weighted_candidate_set("request"), "tied",
                              Eq(A("tied", "weighted_decision_score"),
                                 A("candidate", "weighted_decision_score")))}, L(1))),
            "effects": [["set_attr", "candidate", "status", "proposal"]],
        },
        {
            "name": "cp_mark_weighted_nonwinner", "area": AREA, "order": 26.11,
            "latency_class": "hard_realtime", "batch": True,
            "match": [["agent", "has_cognition_planner_policy", "policy"],
                      ["agent", "has_cognition_plan_request", "request"],
                      ["request", "has_decision_weight_profile", "profile"],
                      ["request", "has_imagined_plan_candidate", "candidate"]],
            "where": And(Eq(A("policy", "enabled"), L(1.0)),
                          Eq(A("request", "status"), L("searching")),
                          Eq(A("request", "search_complete"), L(1.0)),
                          Eq(A("profile", "status"), L("active")),
                          Eq(A("candidate", "status"), L("feasible_path")),
                          Not(Eq(V("candidate"),
                                 Argmax(weighted_candidate_set("request"), "winner",
                                        A("winner", "weighted_decision_score"))))),
            "effects": [["set_attr", "candidate", "status", "decision_weight_not_selected"]],
        },
    ]


def mark_path_search_complete_rule():
    ready = Exists(N("request", "has_frontier"), "frontier",
                   Eq(A("frontier", "status"), L("ready")))
    pending_projection = Exists(
        N("request", "has_imagined_plan_candidate"), "candidate",
        Eq(A("candidate", "status"), L("pending_path_projection")))
    return {
        "name": "cp_mark_path_search_complete", "area": AREA, "order": 26,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Not(ready), Not(pending_projection),
                      Eq(A("request", "search_complete"), L(0.0))),
        "effects": [["set_attr", "request", "search_complete", 1.0]],
    }


def defer_path_request_for_selection_rule():
    ready = Exists(N("request", "has_frontier"), "frontier",
                   Eq(A("frontier", "status"), L("ready")))
    feasible = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                       Eq(A("candidate", "status"), L("feasible_path")))
    pending = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                     Eq(A("candidate", "status"), L("pending_path_projection")))
    return {
        "name": "cp_defer_path_request_for_selection", "area": AREA, "order": 27,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Not(ready), Not(pending), feasible,
                      Eq(A("request", "search_complete"), L(0.0))),
        "effects": [["set_attr", "request", "search_complete", 1.0]],
    }


def close_unresolved_path_projection_rule():
    unresolved = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                       Eq(A("candidate", "status"), L("unresolved_path")))
    ready = Exists(N("request", "has_frontier"), "frontier",
                   Eq(A("frontier", "status"), L("ready")))
    proposal = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                      Eq(A("candidate", "status"), L("proposal")))
    feasible = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                      Eq(A("candidate", "status"), L("feasible_path")))
    return {
        "name": "cp_close_unresolved_path_projection", "area": AREA, "order": 27,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Not(ready), Not(proposal), unresolved),
        "effects": [["set_attr", "request", "status", "unknown"],
                    ["set_attr", "request", "terminal_reason", "incomplete_path_projection"]],
    }


def close_solved_request_rule():
    ready = Exists(N("request", "has_frontier"), "frontier",
                   Eq(A("frontier", "status"), L("ready")))
    candidate = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                       Eq(A("candidate", "status"), L("proposal")))
    feasible = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                      Eq(A("candidate", "status"), L("feasible_path")))
    return {
        "name": "cp_close_solved_request", "area": AREA, "order": 26.2,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")), Not(ready), candidate),
        "effects": [["set_attr", "request", "status", "solved"]],
    }


def terminalize_path_arrival_limit_rule():
    return {
        "name": "cp_terminalize_path_arrival_limit", "area": AREA, "order": 25,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Gte({"type": "Count", "source": N("request", "has_path_arrival")},
                          A("request", "path_arrival_limit"))),
        "effects": [["set_attr", "request", "status", "exhausted"],
                    ["set_attr", "request", "terminal_reason", "path_arrival_limit"]],
    }


def terminalize_depth_rule():
    return {
        "name": "cp_terminalize_depth_bound", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Gte(A("frontier", "depth"), Min(A("request", "depth_limit"), A("policy", "maximum_depth")))),
        "effects": [["set_attr", "frontier", "status", "terminal"],
                    ["set_attr", "frontier", "terminal_reason", "depth_limit"]],
    }


def terminalize_expansion_bound_rule():
    return {
        "name": "cp_terminalize_expansion_bound", "area": AREA, "order": 25,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Gte(A("request", "expanded_count"),
                          Min(A("request", "expansion_limit"), A("policy", "maximum_expansions")))),
        "effects": [["set_attr", "frontier", "status", "terminal"],
                    ["set_attr", "frontier", "terminal_reason", "expansion_limit"]],
    }


def terminalize_unfunded_rule():
    return {
        "name": "cp_terminalize_unfunded_frontier", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "has_expansion_budget_request", "budget_req"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("budget_req", "status"), L("denied"))),
        "effects": [["set_attr", "frontier", "status", "terminal"],
                    ["set_attr", "frontier", "terminal_reason", "budget_denied"]],
    }


def _unseen_successor_exists():
    same_key = And(
        Eq(A("seen", "state_key"), A("successor", "state_key")),
        Eq(A("seen", "model_epoch"), A("request", "model_epoch")),
        Eq(A("seen", "goal_epoch"), A("request", "goal_epoch")),
    )
    unseen_key = Not(Exists(N("request", "has_frontier"), "seen", same_key))
    successor_matches = And(
        Eq(A("successor", "model_epoch"), A("request", "model_epoch")),
        unseen_key,
        state_has_verified_projection("successor", "request"),
    )
    transition_matches = And(
        Eq(A("transition", "source_state_key"), A("frontier", "state_key")),
        Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
        Exists(N("transition", "has_feasibility_receipt"), "receipt",
               verified_receipt("receipt", "request", "transition")),
        Exists(N("transition", "has_successor_state"), "successor", successor_matches),
    )
    return Exists(N("agent", "has_cognition_plan_transition"), "transition", transition_matches)


def terminalize_model_dead_end_rule():
    return {
        "name": "cp_terminalize_model_dead_end", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "has_expansion_budget_request", "budget_req"],
                  ["agent", "has_cognition_plan_transition", "transition"],
                  ["transition", "has_feasibility_receipt", "receipt"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("budget_req", "status"), L("approved")),
                      Eq(A("transition", "source_state_key"), A("frontier", "state_key")),
                      Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                      verified_receipt("receipt", "request", "transition"),
                      Exists(N("transition", "has_successor_state"), "successor",
                             state_has_verified_projection("successor", "request")),
                      Not(_unseen_successor_exists())),
        "effects": [["set_attr", "frontier", "status", "terminal"],
                    ["set_attr", "frontier", "terminal_reason", "duplicate_or_cycle"],
                    ["set_attr", "frontier", "expanded_epoch", T(A("budget_req", "debited_epoch"))],
                    ["set_attr", "frontier", "expanded_counted", 1.0],
                    ["set_attr", "request", "expanded_count", T(Plus(A("request", "expanded_count"), L(1.0))) ]],
    }


def close_request_rule(reason, request_status, order):
    missing = Exists(N("request", "has_frontier"), "frontier",
                     Eq(A("frontier", "terminal_reason"), L("missing_transition")))
    ready = Exists(N("request", "has_frontier"), "frontier",
                   Eq(A("frontier", "status"), L("ready")))
    candidate = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                       Eq(A("candidate", "status"), L("proposal")))
    feasible = Exists(N("request", "has_imagined_plan_candidate"), "candidate",
                      Eq(A("candidate", "status"), L("feasible_path")))
    return {
        "name": f"cp_close_request_{reason}", "area": AREA, "order": order,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Not(ready), Not(candidate), Not(feasible),
                      missing if request_status == "unknown" else Not(missing)),
        "effects": [["set_attr", "request", "status", request_status],
                    ["set_attr", "request", "terminal_reason", reason]],
    }


def terminalize_missing_transition_rule():
    return {
        "name": "cp_terminalize_missing_transition", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "has_expansion_budget_request", "budget_req"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("budget_req", "status"), L("approved")),
                      Not(Eq(A("request", "model_complete"), L(1.0))),
                      Eq({"type": "Count", "source": Filter(
                          N("agent", "has_cognition_plan_transition"), "transition",
                          And(Eq(A("transition", "source_state_key"), A("frontier", "state_key")),
                              Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                              Exists(N("transition", "has_feasibility_receipt"), "receipt",
                                     verified_receipt("receipt", "request", "transition"))))}, ZERO)),
        "effects": [["set_attr", "frontier", "status", "terminal"],
                    ["set_attr", "frontier", "terminal_reason", "missing_transition"],
                    ["set_attr", "frontier", "expanded_epoch", T(A("budget_req", "debited_epoch"))],
                    ["set_attr", "frontier", "expanded_counted", 1.0],
                    ["set_attr", "request", "expanded_count", T(Plus(A("request", "expanded_count"), L(1.0))) ]],
    }


def terminalize_complete_frontier_rule():
    return {
        "name": "cp_terminalize_complete_frontier", "area": AREA, "order": 24,
        "latency_class": "hard_realtime", "batch": False,
        "match": [["agent", "has_cognition_planner_policy", "policy"],
                  ["agent", "has_cognition_plan_request", "request"],
                  ["request", "has_frontier", "frontier"],
                  ["frontier", "has_expansion_budget_request", "budget_req"]],
        "where": And(Eq(A("policy", "enabled"), L(1.0)),
                      Eq(A("request", "status"), L("searching")),
                      Eq(A("request", "model_complete"), L(1.0)),
                      Eq(A("frontier", "status"), L("ready")),
                      Eq(A("budget_req", "status"), L("approved")),
                      Eq({"type": "Count", "source": Filter(
                          N("agent", "has_cognition_plan_transition"), "transition",
                          And(Eq(A("transition", "source_state_key"), A("frontier", "state_key")),
                              Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
                              Exists(N("transition", "has_feasibility_receipt"), "receipt",
                                     verified_receipt("receipt", "request", "transition"))))}, ZERO)),
        "effects": [["set_attr", "frontier", "status", "terminal"],
                    ["set_attr", "frontier", "terminal_reason", "frontier_closed"],
                    ["set_attr", "frontier", "expanded_epoch", T(A("budget_req", "debited_epoch"))],
                    ["set_attr", "frontier", "expanded_counted", 1.0],
                    ["set_attr", "request", "expanded_count", T(Plus(A("request", "expanded_count"), L(1.0))) ]],
    }


def build_seed():
    specs = production_specs()
    return {
        "id": "cognition_planner", "version": "1.3.0", "depends_on": ["thinking_budget", "generative_world_model", "cognition_manifold", "default_mode_core"],
        "self_load_only": True,
        "area": AREA,
        "description": "Opt-in graph-resident bounded planning with complete linked path arrivals over explicit versioned model transitions; emits advisory imagined candidates only.",
        "microtheory": {"name": AREA, "description": "Bounded, funded frontier search with graph-resident path provenance."},
        "nodes": [{"local_id": 0, "type": "CognitionPlannerPolicy", "attrs": {
            "enabled": 0.0, "maximum_depth": 8.0, "maximum_expansions": 256.0,
            "maximum_path_arrivals": 4096.0,
            "single_path_per_state": 0.0,
            "singular_candidate_selection": 0.0,
            "expansion_cost": 1.0, "maximum_branching": 8.0,
            "current_model_epoch": -1.0, "current_goal_epoch": -1.0,
            "current_manifold_epoch": -1.0,
            "current_model_id": "", "current_goal_id": "",
            "current_manifold_id": "",
        }}],
        "edges": [{"src": {"role": "agent_root"}, "type": "has_cognition_planner_policy", "tgt": {"local": 0}, "attrs": {}}],
        "productions": productions(),
        "rules": [terminalize_deadline_rule(), terminalize_prebind_stale_request_rule(), bind_model_start_state_rule(), bind_model_goal_state_rule(), terminalize_unbound_model_request_rule(), terminalize_stale_request_rule(), root_rule(), budget_request_rule(), adapt_native_model_transition_rule(), expand_rule(), preserve_duplicate_state_path_rule(), materialize_path_arrival_rule(), inherit_path_root_action_rule(), count_expansion_rule(), solve_rule(),
                  audit_path_projection_rule(),
                  classify_path_projection_rule("feasible_path", And(
                      Eq(A("candidate", "projection_support"), L(1.0)),
                      Eq(A("candidate", "projection_resolved"), L(1.0)),
                      Eq(A("candidate", "projection_loss"), ZERO),
                      Eq(A("candidate", "projection_information_loss"), ZERO),
                      Gte(A("candidate", "projection_horizon"), A("request", "required_horizon"))), 25),
                  classify_path_projection_rule("infeasible_path", And(
                      Eq(A("candidate", "projection_support"), L(1.0)),
                      Eq(A("candidate", "projection_resolved"), L(1.0)),
                      Gt(A("candidate", "projection_loss"), ZERO)), 25),
                  classify_path_projection_rule("unresolved_path", Or(
                      Eq(A("candidate", "projection_support"), ZERO),
                      Eq(A("candidate", "projection_resolved"), ZERO),
                      Gt(A("candidate", "projection_information_loss"), ZERO),
                      Lt(A("candidate", "projection_horizon"), A("request", "required_horizon"))), 25),
                  mark_path_search_complete_rule(), defer_path_request_for_selection_rule(),
                  *weighted_score_rule(), finalize_path_candidate_selection_rule(),
                  terminalize_path_arrival_limit_rule(), close_unresolved_path_projection_rule(),
                  close_solved_request_rule(),
                  terminalize_depth_rule(), terminalize_expansion_bound_rule(), terminalize_unfunded_rule(),
                  terminalize_missing_transition_rule(), terminalize_complete_frontier_rule(),
                  terminalize_model_dead_end_rule(),
                  close_request_rule("missing_transition", "unknown", 27),
                  close_request_rule("frontier_closed", "exhausted", 28)],
    }


def main():
    OUT.write_text(json.dumps(build_seed(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
