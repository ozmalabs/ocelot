#!/usr/bin/env python3
"""Emit seeds/autonomous_experiment_refinement_live_reuse.json (graph data only).

Additive companion seed for the deployed autonomous experiment refinement
module.  Extends the retained method-shape mechanism to FUTURE eligible
fresh/revised real refinement problems without a held-out key, without
operation-name or family-specific literals, and without reusing a problem's
own designs as evidence.

Every decision is a Rust graph rule in the emitted manifest:
  * gate unmeasured real design candidates before response measurement;
  * match an adopted, lineage-current method shape only when its contrastive
    evidence is strictly disjoint from the target problem/subject and the
    target signature (calibration + guards + scoring, never response fields)
    is covered;
  * select the lexicographically first covered unmeasured design BEFORE any
    design observation exists, and persist a decision ledger node recording
    the evidence keys, disjointness, pre-measurement observation count and
    calibration/guard/scoring cost;
  * defer honestly with no method/guard failure/wrong lineage, reopen on
    method restore, finalize after the selected design is judged, and mark
    unselected candidates deferred without measuring them.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds/autonomous_experiment_refinement_live_reuse.json"

SEED_ID = "autonomous_experiment_refinement_live_reuse"
VERSION = "1.0.0"

POLICY_TYPE = "RefinementPolicy"
PROBLEM_TYPE = "RefinementProblem"
DESIGN_TYPE = "ProbeDesign"
CALIB_TYPE = "CalibrationProbe"
GUARD_TYPE = "GuardProbe"
SCORING_TYPE = "ScoringProbe"
OBS_TYPE = "ProbeObservation"
METHOD_TYPE = "MethodShape"
SOURCE_TYPE = "RefinementSource"
DECISION_TYPE = "LiveReuseDecision"


def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": V(node), "key": key}


def Eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


def Lt(a, b):
    return {"type": "Lt", "a": a, "b": b}


def Gte(a, b):
    return {"type": "Gte", "a": a, "b": b}


def And(*items):
    return {"type": "And", "items": list(items)}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Not(arg):
    return {"type": "Not", "arg": arg}


def Exists(source, var_name, predicate):
    return {"type": "Exists", "source": source, "var_name": var_name,
            "predicate": predicate}


def Filter(source, var_name, predicate):
    return {"type": "Filter", "source": source, "var_name": var_name,
            "predicate": predicate}


def Count(source):
    return {"type": "Count", "source": source}


def NodesOfType(node_type):
    return {"type": "NodesOfType", "node_type": node_type}


def Neighbours(node, edge_type):
    return {"type": "Neighbours", "node": V(node), "edge_type": edge_type}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A("pol", "enabled"), L(1.0)),
               Eq(A("pol", "observe"), L(1.0)))


def rule(name, order, match, where, effects):
    return {
        "name": name,
        "area": "autonomous_experiment_refinement_live_reuse",
        "order": order,
        "latency_class": "soft_realtime" if order >= 20 else "hard_realtime",
        "match": match,
        "where": where,
        "effects": effects,
        "batch": False,
    }


def no_design_observation(design_var):
    return Not(Exists(
        NodesOfType(OBS_TYPE), "obs0",
        And(Eq(A("obs0", "probe_key"), A(design_var, "probe_key")),
            Eq(A("obs0", "probe_kind"), L("design")))))


def selected_design_exists(prob_var="prob"):
    return Exists(
        NodesOfType(DESIGN_TYPE), "sel",
        And(Eq(A("sel", "problem_key"), A(prob_var, "problem_key")),
            Eq(A("sel", "selected"), L(1.0))))


def no_selected_design(prob_var="prob"):
    return Not(selected_design_exists(prob_var))


def adopted_current_method():
    return Exists(
        NodesOfType(METHOD_TYPE), "m0",
        And(Eq(A("m0", "status"), L("adopted")),
            Eq(A("m0", "lineage_current"), L(1.0)),
            Eq(A("m0", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("m0", "experiments_sha256"),
               A("src", "experiments_sha256"))))


def evidence_design_disjoint(design_key_expr):
    """Evidence design exists, was judged, and is disjoint from target."""
    return Exists(
        NodesOfType(DESIGN_TYPE), "ev",
        And(Eq(A("ev", "design_key"), design_key_expr),
            Eq(A("ev", "judged"), L(1.0)),
            Eq(A("ev", "signature_stamped"), L(1.0)),
            Eq(A("ev", "problem_scope"), L("real")),
            Not(Eq(A("ev", "problem_key"), A("prob", "problem_key"))),
            Not(Eq(A("ev", "subject_key"), A("prob", "subject_key")))))


def count_for_problem(node_type, extra_pred):
    return Count(Filter(
        NodesOfType(node_type), "cx",
        And(Eq(A("cx", "problem_key"), A("prob", "problem_key")),
            extra_pred)))


def build() -> dict:
    rules = []

    # 1. Gate every unmeasured real design candidate before it can be probed.
    #    The ordinary worker's candidate response is never measured until the
    #    graph has chosen one by the retained method shape (or deferred).
    rules.append(rule(
        "arlr_gate_real_design_execution", 27,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("d", "problem_scope"), L("real")),
            Eq(A("d", "executable"), L(1.0)),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            no_design_observation("d"),
        ),
        [
            ["set_attr", "d", "executable", 0.0],
            ["set_attr", "d", "live_reuse_gated", 1.0],
            ["set_attr", "d", "live_reuse_gate_reason",
             "awaiting_method_guided_selection"],
        ],
    ))

    # 2. Match the retained method shape against a fresh real design's
    #    calibrated signature, requiring strict evidence disjointness.
    rules.append(rule(
        "arlr_mark_real_design_method_match", 71,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "problem_scope"), L("real")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Eq(A("d", "method_match"), L(0.0)),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            no_design_observation("d"),
            Eq(A("m", "status"), L("adopted")),
            Eq(A("m", "lineage_current"), L(1.0)),
            Gte(A("m", "fixed_count"), A("pol", "min_fixed_count")),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("m", "experiments_sha256"),
               A("src", "experiments_sha256")),
            Eq(A("prob", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("d", "worker_sha256"), A("src", "worker_sha256")),
            Covers(A("m", "template"), A("d", "signature")),
            Not(Eq(A("m", "evidence_first"), A("m", "evidence_second"))),
            Not(Eq(A("d", "design_key"), A("m", "evidence_first"))),
            Not(Eq(A("d", "design_key"), A("m", "evidence_second"))),
            evidence_design_disjoint(A("m", "evidence_first")),
            evidence_design_disjoint(A("m", "evidence_second")),
        ),
        [
            ["set_attr", "d", "method_match", 1.0],
            ["set_attr", "d", "matched_method_key",
             term(A("m", "method_key"))],
            ["set_attr", "d", "live_reuse_match_reason",
             "covers_disjoint_adopted_method_signature"],
        ],
    ))

    # 3. Defer a fresh real problem when guards established a failure.
    rules.append(rule(
        "arlr_defer_real_guards_failed", 72,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(0.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Not(Eq(A("prob", "live_reuse_status"),
                   L("deferred_guard_failure"))),
            no_selected_design("prob"),
        ),
        [
            ["set_attr", "prob", "live_reuse_status",
             "deferred_guard_failure"],
            ["set_attr", "prob", "selection_status",
             "deferred_guard_failure"],
        ],
    ))

    # 4. Defer a fresh real problem with no adopted, lineage-current method.
    rules.append(rule(
        "arlr_defer_real_no_method", 72,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Not(Eq(A("prob", "live_reuse_status"), L("deferred_no_method"))),
            no_selected_design("prob"),
            Not(adopted_current_method()),
        ),
        [
            ["set_attr", "prob", "live_reuse_status", "deferred_no_method"],
            ["set_attr", "prob", "selection_status",
             "deferred_no_adopted_method"],
        ],
    ))

    # 5. Defer when an adopted current method covers none of the fresh
    #    problem's calibrated candidate signatures.
    rules.append(rule(
        "arlr_defer_real_no_covered_design", 74,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Not(Or(Eq(A("prob", "live_reuse_status"),
                      L("deferred_no_covered_design")),
                   Eq(A("prob", "live_reuse_status"),
                      L("deferred_no_method")))),
            no_selected_design("prob"),
            adopted_current_method(),
            Not(Exists(Neighbours("prob", "has_probe_design"), "dm",
                       Eq(A("dm", "method_match"), L(1.0)))),
        ),
        [
            ["set_attr", "prob", "live_reuse_status",
             "deferred_no_covered_design"],
            ["set_attr", "prob", "selection_status",
             "deferred_unidentifiable_no_covered_design"],
        ],
    ))

    # 6. Reopen a no-method deferral when a current method is restored.
    rules.append(rule(
        "arlr_reopen_real_on_method", 75,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "live_reuse_status"), L("deferred_no_method")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Eq(A("m", "status"), L("adopted")),
            Eq(A("m", "lineage_current"), L(1.0)),
            Gte(A("m", "fixed_count"), A("pol", "min_fixed_count")),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("m", "experiments_sha256"),
               A("src", "experiments_sha256")),
            Covers(A("m", "template"), A("d", "signature")),
            Not(Eq(A("m", "evidence_first"), A("m", "evidence_second"))),
            Not(Eq(A("d", "design_key"), A("m", "evidence_first"))),
            Not(Eq(A("d", "design_key"), A("m", "evidence_second"))),
            evidence_design_disjoint(A("m", "evidence_first")),
            evidence_design_disjoint(A("m", "evidence_second")),
        ),
        [
            ["set_attr", "prob", "live_reuse_status", "reopened_for_method"],
            ["set_attr", "prob", "selection_status", "reopened_for_method"],
        ],
    ))

    # 7. First method-guided choice BEFORE measuring any candidate response.
    rules.append(rule(
        "arlr_select_real_design_by_method", 73,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "problem_scope"), L("real")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Eq(A("d", "method_match"), L(1.0)),
            Eq(A("d", "matched_method_key"), A("m", "method_key")),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            no_design_observation("d"),
            Eq(A("m", "status"), L("adopted")),
            Eq(A("m", "lineage_current"), L(1.0)),
            Gte(A("m", "fixed_count"), A("pol", "min_fixed_count")),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("m", "experiments_sha256"),
               A("src", "experiments_sha256")),
            Eq(A("prob", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("d", "worker_sha256"), A("src", "worker_sha256")),
            Covers(A("m", "template"), A("d", "signature")),
            Not(Eq(A("m", "evidence_first"), A("m", "evidence_second"))),
            Not(Eq(A("d", "design_key"), A("m", "evidence_first"))),
            Not(Eq(A("d", "design_key"), A("m", "evidence_second"))),
            evidence_design_disjoint(A("m", "evidence_first")),
            evidence_design_disjoint(A("m", "evidence_second")),
            Not(Exists(Neighbours("prob", "has_probe_design"), "d2",
                       And(Eq(A("d2", "method_match"), L(1.0)),
                           Lt(A("d2", "design_key"),
                              A("d", "design_key"))))),
            no_selected_design("prob"),
        ),
        [
            ["set_attr", "d", "selected", 1.0],
            ["set_attr", "d", "executable", 1.0],
            ["set_attr", "d", "live_reuse_selected", 1.0],
            ["set_attr", "d", "selection_reason",
             "method_covered_signature_before_response_measurement"],
            ["set_attr", "prob", "selection_status", "selected_by_method"],
            ["set_attr", "prob", "selected_design_key",
             term(A("d", "design_key"))],
            ["set_attr", "prob", "live_reuse_status", "method_selected"],
            ["set_attr", "prob", "live_reuse_method_key",
             term(A("m", "method_key"))],
            ["add_node", "dec", DECISION_TYPE, {
                "decision_key": term(StringConcat([
                    L("live_reuse:"), A("prob", "problem_key"), L(":"),
                    A("d", "design_key"), L(":"), A("m", "method_key")])),
                "problem_key": term(A("prob", "problem_key")),
                "subject_key": term(A("prob", "subject_key")),
                "plan_key": term(A("prob", "plan_key")),
                "design_key": term(A("d", "design_key")),
                "operation_key": term(A("d", "operation_key")),
                "method_key": term(A("m", "method_key")),
                "method_status": term(A("m", "status")),
                "method_fixed_count": term(A("m", "fixed_count")),
                "evidence_first": term(A("m", "evidence_first")),
                "evidence_second": term(A("m", "evidence_second")),
                "disjoint_evidence": 1.0,
                "response_free_pre_measurement": 1.0,
                "phase": "pre_measurement",
                "selection_basis": "covers_calibrated_signature_only",
                "design_observations_at_selection": term(count_for_problem(
                    OBS_TYPE,
                    And(Eq(A("cx", "probe_kind"), L("design"))))),
                "calibration_cost_probes": term(count_for_problem(
                    CALIB_TYPE, Eq(A("cx", "judged"), L(1.0)))),
                "guard_cost_probes": term(count_for_problem(
                    GUARD_TYPE, Eq(A("cx", "judged"), L(1.0)))),
                "scoring_cost_probes": term(count_for_problem(
                    SCORING_TYPE, Eq(A("cx", "judged"), L(1.0)))),
                "design_candidates_total": term(Count(Filter(
                    NodesOfType(DESIGN_TYPE), "dx",
                    Eq(A("dx", "problem_key"), A("prob", "problem_key"))))),
                "matched_candidates": term(Count(Filter(
                    NodesOfType(DESIGN_TYPE), "dm",
                    And(Eq(A("dm", "problem_key"), A("prob", "problem_key")),
                        Eq(A("dm", "method_match"), L(1.0)))))),
                "status": "chosen",
                "provenance": "graph_method_guided_real_reuse",
            }],
        ],
    ))

    # 8. Finalize only after the method-chosen design has been judged.
    rules.append(rule(
        "arlr_finalize_real_selected", 79,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "selected"), L(1.0)),
            Eq(A("d", "judged"), L(1.0)),
            Not(Eq(A("prob", "live_reuse_status"), L("completed"))),
        ),
        [
            ["set_attr", "prob", "live_reuse_status", "completed"],
            ["set_attr", "prob", "selection_status",
             "selected_by_method_measured"],
            ["set_attr", "prob", "live_reuse_outcome_key",
             term(A("d", "design_key"))],
            ["set_attr", "prob", "live_reuse_gain",
             term(A("d", "discriminating"))],
        ],
    ))

    # 9. After selection, mark every unmeasured real candidate explicitly
    #    deferred without executing it (no candidate flush).
    rules.append(rule(
        "arlr_defer_unselected_real_designs", 74,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "live_reuse_gated"), L(1.0)),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            Not(Eq(A("d", "live_reuse_deferred"), L(1.0))),
            selected_design_exists("prob"),
        ),
        [
            ["set_attr", "d", "live_reuse_deferred", 1.0],
            ["set_attr", "d", "status", "deferred_unselected_by_method"],
        ],
    ))

    return {
        "id": SEED_ID,
        "version": VERSION,
        "depends_on": [],
        "area": SEED_ID,
        "description": (
            "Additive production integration for method-guided real "
            "refinement reuse: gates unmeasured real candidate responses, "
            "matches adopted lineage-current method shapes against strictly "
            "disjoint evidence and calibrated signatures, selects before "
            "measurement, defers honestly without a method, and preserves "
            "control/withdraw-restore and stale-lineage behavior."),
        "microtheory": {
            "name": SEED_ID,
            "description": (
                "Live method reuse for fresh/revised real refinement "
                "problems with no held-out key and no operation/family "
                "specific literals."),
        },
        "nodes": [],
        "edges": [],
        "productions": [],
        "rules": rules,
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
