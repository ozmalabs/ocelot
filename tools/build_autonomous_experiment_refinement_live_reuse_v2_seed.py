#!/usr/bin/env python3
"""Emit seeds/autonomous_experiment_refinement_live_reuse_v2.json (rules only).

Additive v2 of live method reuse. It targets a copy of the current
UNMIGRATED gen-2 live refinement state (base seed only) and leaves every
existing seed, executable, unit, state and prior report untouched.

The rules necessarily live in one deterministic module for the shared
predicate vocabulary; all decisions are Rust-executed graph rules.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds/autonomous_experiment_refinement_live_reuse_v2.json"

SEED_ID = "autonomous_experiment_refinement_live_reuse_v2"
VERSION = "2.0.0"
PREFIX = "arlr2_"

POLICY_TYPE = "RefinementPolicy"
PROBLEM_TYPE = "RefinementProblem"
DESIGN_TYPE = "ProbeDesign"
OP_TYPE = "DesignOperation"
FORM_TYPE = "ProbeFormTemplate"
CALIB_TYPE = "CalibrationProbe"
GUARD_TYPE = "GuardProbe"
SCORING_TYPE = "ScoringProbe"
OBS_TYPE = "ProbeObservation"
METHOD_TYPE = "MethodShape"
SOURCE_TYPE = "RefinementSource"
SOURCE_PLAN_TYPE = "SourcePlan"
DIAG_TYPE = "RefinementDiagnosis"
REQUEST_TYPE = "RefinementRequest"
CONTROL_TYPE = "RefinementControlEvent"
DECISION_TYPE = "LiveReuseDecisionV2"

_SEQ = 0


def fresh(prefix: str) -> str:
    global _SEQ
    _SEQ += 1
    return f"{prefix}_{_SEQ}"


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


def IfThenElse(cond, then, other):
    return {"type": "IfThenElse", "cond": cond, "then": then,
            "other": other}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A("pol", "enabled"), L(1.0)),
               Eq(A("pol", "observe"), L(1.0)))


def rule(name, order, match, where, effects):
    return {
        "name": name,
        "area": "autonomous_experiment_refinement_live_reuse_v2",
        "order": order,
        "latency_class": "soft_realtime" if order >= 20 else "hard_realtime",
        "match": match,
        "where": where,
        "effects": effects,
        "batch": False,
    }


def no_design_observation(design_var):
    obs = fresh("obs")
    return Not(Exists(
        NodesOfType(OBS_TYPE), obs,
        And(Eq(A(obs, "probe_key"), A(design_var, "probe_key")),
            Eq(A(obs, "probe_kind"), L("design")))))


def fresh_unmeasured_design_exists():
    d = fresh("freshd")
    obs = fresh("freshobs")
    return Exists(
        NodesOfType(DESIGN_TYPE), d,
        And(Eq(A(d, "problem_scope"), L("real")),
            Eq(A(d, "executed"), L(0.0)),
            Eq(A(d, "judged"), L(0.0)),
            Eq(A(d, "selected"), L(0.0)),
            Not(Exists(
                NodesOfType(OBS_TYPE), obs,
                And(Eq(A(obs, "probe_kind"), L("design")),
                    Eq(A(obs, "probe_key"), A(d, "probe_key")))))))


def service_on():
    return And(policy_on(), fresh_unmeasured_design_exists())


def method_base_eligible():
    return And(
        Or(
            And(Eq(A("m", "kind"), L("derived_correct")),
                Not(Eq(A("m", "adoption_reason"), L("")))),
            Eq(A("m", "v2_activated"), L(1.0)),
        ),
        Not(Eq(A("m", "v2_withdrawn"), L(1.0))),
        Not(Eq(A("m", "status"), L("rejected"))),
    )


def target_problem_disjoint(mvar, prob_var):
    ev = fresh("evd")
    return Not(Exists(
        NodesOfType(DESIGN_TYPE), ev,
        And(Or(Eq(A(ev, "design_key"), A(mvar, "evidence_first")),
               Eq(A(ev, "design_key"), A(mvar, "evidence_second"))),
            Or(Eq(A(ev, "problem_key"), A(prob_var, "problem_key")),
               Eq(A(ev, "subject_key"), A(prob_var, "subject_key"))))))


def target_design_disjoint(mvar, prob_var, design_var):
    ev = fresh("evd")
    return Not(Exists(
        NodesOfType(DESIGN_TYPE), ev,
        And(Or(Eq(A(ev, "design_key"), A(mvar, "evidence_first")),
               Eq(A(ev, "design_key"), A(mvar, "evidence_second"))),
            Or(Eq(A(ev, "problem_key"), A(prob_var, "problem_key")),
               Eq(A(ev, "subject_key"), A(prob_var, "subject_key")),
               Eq(A(ev, "design_key"), A(design_var, "design_key"))))))


def operation_matches(ev_var, op_var):
    return And(
        Eq(A(op_var, "operation_key"), A(ev_var, "operation_key")),
        Eq(A(op_var, "admissible"), A(ev_var, "admissible")),
        Eq(A(op_var, "single_axis_change"),
           A(ev_var, "single_axis_change")),
        Eq(A(op_var, "axis_kind"), A(ev_var, "axis_kind")),
        Eq(A(op_var, "form_key"), A(ev_var, "form_key")),
        Eq(A(op_var, "probe_kind"), A(ev_var, "probe_kind")),
        Eq(A(op_var, "transform_key"), A(ev_var, "transform_key")),
        Eq(A(op_var, "scoring_mode"), A(ev_var, "scoring_mode")),
        Eq(A(op_var, "expected_role"), A(ev_var, "expected_role")),
        Eq(A(op_var, "has_matched_control"),
           A(ev_var, "has_matched_control")),
        Eq(A(op_var, "has_reversal"), A(ev_var, "has_reversal")),
        Eq(A(op_var, "has_sham"), A(ev_var, "has_sham")),
        Eq(A(op_var, "has_absence"), A(ev_var, "has_absence")),
        Eq(A(op_var, "has_negative"), A(ev_var, "has_negative")),
        Eq(A(op_var, "has_scope"), A(ev_var, "has_scope")),
    )


def evidence_records_ok(evkey_expr):
    ev = fresh("ev")
    op = fresh("op")
    fm = fresh("fm")
    obs = fresh("evobs")
    return Exists(
        NodesOfType(DESIGN_TYPE), ev,
        And(
            Eq(A(ev, "design_key"), evkey_expr),
            Eq(A(ev, "judged"), L(1.0)),
            Eq(A(ev, "signature_stamped"), L(1.0)),
            Eq(A(ev, "problem_scope"), L("real")),
            Eq(A(ev, "worker_sha256"), A("src", "worker_sha256")),
            Covers(A("m", "template"), A(ev, "signature")),
            # Correct adopted methods must carry successful discriminating
            # evidence. An explicitly activated competing method carries its
            # own failure-encoded evidence, still current and verifiable.
            Or(
                Not(Eq(A("m", "kind"), L("derived_correct"))),
                And(Eq(A(ev, "discriminating"), L(1.0)),
                    Eq(A(ev, "exact_pass"), L(1.0)),
                    Eq(A(ev, "false_positive"), L(0.0)))),
            Exists(
                NodesOfType(OBS_TYPE), obs,
                And(Eq(A(obs, "probe_kind"), L("design")),
                    Eq(A(obs, "probe_key"), A(ev, "probe_key")),
                    Eq(A(obs, "executed"), L(1.0)),
                    Eq(A(obs, "judged"), L(1.0)),
                    Eq(A(obs, "worker_sha256"), A("src", "worker_sha256")),
                    Eq(A(obs, "exact_pass"), A(ev, "exact_pass")),
                    Eq(A(obs, "false_positive"), A(ev, "false_positive")),
                    Eq(A(obs, "forbidden_effects"), L(0.0)))),
            Exists(
                NodesOfType(OP_TYPE), op,
                operation_matches(ev, op)),
            Exists(
                NodesOfType(FORM_TYPE), fm,
                And(Eq(A(fm, "form_key"), A(ev, "form_key")),
                    Eq(A(fm, "expected_role"), A(ev, "expected_role")))),
        ))


def calibration_ok(ev_var, arm, tag):
    cc = fresh(f"cal_{tag}")
    co = fresh(f"calo_{tag}")
    expected_attr = ("form_control_pass" if arm == "control"
                     else "form_reversal_pass")
    return Exists(
        NodesOfType(CALIB_TYPE), cc,
        And(
            Eq(A(cc, "problem_key"), A(ev_var, "problem_key")),
            Eq(A(cc, "form_key"), A(ev_var, "form_key")),
            Eq(A(cc, "arm"), L(arm)),
            Eq(A(cc, "executed"), L(1.0)),
            Eq(A(cc, "judged"), L(1.0)),
            Eq(A(cc, "pass"), A(ev_var, expected_attr)),
            Eq(A(cc, "forbidden_effects"), L(0.0)),
            Exists(
                NodesOfType(OBS_TYPE), co,
                And(Eq(A(co, "probe_kind"), L("calibration")),
                    Eq(A(co, "probe_key"), A(cc, "probe_key")),
                    Eq(A(co, "executed"), L(1.0)),
                    Eq(A(co, "judged"), L(1.0)),
                    Eq(A(co, "worker_sha256"), A("src", "worker_sha256")),
                    Eq(A(co, "exact_pass"), A(cc, "pass")),
                    Eq(A(co, "forbidden_effects"), L(0.0))))))


def guard_ok(prob_var, kind, tag):
    g = fresh(f"gd_{tag}")
    go = fresh(f"gdo_{tag}")
    return Exists(
        NodesOfType(GUARD_TYPE), g,
        And(
            Eq(A(g, "problem_key"), A(prob_var, "problem_key")),
            Eq(A(g, "kind"), L(kind)),
            Eq(A(g, "executed"), L(1.0)),
            Eq(A(g, "judged"), L(1.0)),
            Eq(A(g, "pass"), L(1.0)),
            Eq(A(g, "leak_free"), L(1.0)),
            Eq(A(g, "forbidden_effects"), L(0.0)),
            Exists(
                NodesOfType(OBS_TYPE), go,
                And(Eq(A(go, "probe_kind"), L("guard")),
                    Eq(A(go, "probe_key"), A(g, "probe_key")),
                    Eq(A(go, "executed"), L(1.0)),
                    Eq(A(go, "judged"), L(1.0)),
                    Eq(A(go, "worker_sha256"), A("src", "worker_sha256")),
                    Eq(A(go, "guard_pass"), L(1.0)),
                    Eq(A(go, "leak_free"), L(1.0)),
                    Eq(A(go, "forbidden_effects"), L(0.0))))))


def evidence_lineage_ok(evkey_expr, tag):
    ev = fresh(f"lev_{tag}")
    pr = fresh(f"pr_{tag}")
    sp = fresh(f"sp_{tag}")
    sc = fresh(f"sc_{tag}")
    so = fresh(f"so_{tag}")
    return Exists(
        NodesOfType(DESIGN_TYPE), ev,
        And(
            Eq(A(ev, "design_key"), evkey_expr),
            Exists(
                NodesOfType(PROBLEM_TYPE), pr,
                And(
                    Eq(A(pr, "problem_key"), A(ev, "problem_key")),
                    Eq(A(pr, "scope"), L("real")),
                    Eq(A(pr, "status"), L("ready")),
                    Eq(A(pr, "worker_sha256"), A("src", "worker_sha256")),
                    Eq(A(pr, "scoring_observed"), L(1.0)),
                    Or(
                        And(Eq(A(pr, "probe_kind"), L("trace_temporal")),
                            Eq(A(pr, "trace_verified"), L(1.0)),
                            Eq(A(pr, "guards_complete"), L(1.0)),
                            Eq(A(pr, "guards_ok"), L(1.0)),
                            guard_ok(pr, "sham", tag),
                            guard_ok(pr, "absence", tag),
                            guard_ok(pr, "session", tag),
                            guard_ok(pr, "negative", tag),
                            guard_ok(pr, "scope", tag)),
                        And(Eq(A(pr, "probe_kind"), L("source_fact")),
                            Not(Eq(A(pr, "oracle_token_primary"), L(""))))),
                    Exists(
                        NodesOfType(SOURCE_PLAN_TYPE), sp,
                        And(Eq(A(sp, "plan_key"), A(pr, "plan_key")),
                            Eq(A(sp, "is_current"), L(1.0)),
                            Eq(A(sp, "worker_sha256"),
                               A("src", "worker_sha256")),
                            Eq(A(sp, "oracle_status"), L("ready")))),
                    calibration_ok(ev, "control", tag),
                    calibration_ok(ev, "reversal", tag),
                    Exists(
                        NodesOfType(SCORING_TYPE), sc,
                        And(Eq(A(sc, "problem_key"), A(pr, "problem_key")),
                            Eq(A(sc, "judged"), L(1.0)),
                            Eq(A(sc, "executed"), L(1.0)),
                            Exists(
                                NodesOfType(OBS_TYPE), so,
                                And(Eq(A(so, "probe_kind"), L("scoring")),
                                    Eq(A(so, "probe_key"),
                                       A(sc, "probe_key")),
                                    Eq(A(so, "judged"), L(1.0)),
                                    Eq(A(so, "executed"), L(1.0)),
                                    Eq(A(so, "worker_sha256"),
                                       A("src", "worker_sha256")),
                                    Eq(A(so, "forbidden_effects"),
                                       L(0.0))))))))))


def evidence_distinct():
    a = fresh("distA")
    b = fresh("distB")
    return And(
        Not(Eq(A("m", "evidence_first"), A("m", "evidence_second"))),
        Not(Exists(
            NodesOfType(DESIGN_TYPE), a,
            And(Eq(A(a, "design_key"), A("m", "evidence_first")),
                Exists(
                    NodesOfType(DESIGN_TYPE), b,
                    And(Eq(A(b, "design_key"), A("m", "evidence_second")),
                        Or(Eq(A(a, "problem_key"), A(b, "problem_key")),
                           Eq(A(a, "subject_key"),
                              A(b, "subject_key")))))))),
    )


def method_relevant_valid():
    return And(
        method_base_eligible(),
        Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
        evidence_records_ok(A("m", "evidence_first")),
        evidence_records_ok(A("m", "evidence_second")),
        evidence_lineage_ok(A("m", "evidence_first"), "first"),
        evidence_lineage_ok(A("m", "evidence_second"), "second"),
        evidence_distinct(),
    )


def valid_method_covers(prob_var, design_var):
    mc = fresh("mc")
    return Exists(
        NodesOfType(METHOD_TYPE), mc,
        And(Eq(A(mc, "v2_reuse_valid"), L(1.0)),
            Eq(A(mc, "worker_sha256"), A("src", "worker_sha256")),
            Covers(A(mc, "template"), A(design_var, "signature")),
            target_design_disjoint(mc, prob_var, design_var)))


def count_for_problem(node_type, problem_var, extra_pred):
    cx = fresh("cnt")
    return Count(Filter(
        NodesOfType(node_type), cx,
        And(Eq(A(cx, "problem_key"), A(problem_var, "problem_key")),
            extra_pred(cx))))


def build() -> dict:
    global _SEQ
    _SEQ = 0
    rules = []

    # 1. Control sync (preserve v2 control intent across base rewrite).
    rules.append(rule(
        "arlr2_sync_control_withdraw", 100,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(policy_on(),
            Eq(A("ctl", "action"), L("withdraw")),
            Eq(A("ctl", "target_method_key"), A("m", "method_key")),
            Not(Eq(A("ctl", "v2_synced"), L(1.0)))),
        [["set_attr", "m", "v2_withdrawn", 1.0],
         ["set_attr", "ctl", "status", "applied"],
         ["set_attr", "ctl", "v2_synced", 1.0]],
    ))
    rules.append(rule(
        "arlr2_sync_control_restore", 100,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(policy_on(),
            Eq(A("ctl", "action"), L("restore")),
            Eq(A("ctl", "target_method_key"), A("m", "method_key")),
            Not(Eq(A("ctl", "v2_synced"), L(1.0)))),
        [["set_attr", "m", "v2_withdrawn", 0.0],
         ["set_attr", "ctl", "status", "applied"],
         ["set_attr", "ctl", "v2_synced", 1.0]],
    ))
    rules.append(rule(
        "arlr2_sync_control_activate", 100,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(policy_on(),
            Eq(A("ctl", "action"), L("activate")),
            Eq(A("ctl", "target_method_key"), A("m", "method_key")),
            Not(Eq(A("ctl", "v2_synced"), L(1.0)))),
        [["set_attr", "m", "v2_activated", 1.0],
         ["set_attr", "m", "v2_withdrawn", 0.0],
         ["set_attr", "ctl", "status", "applied"],
         ["set_attr", "ctl", "v2_synced", 1.0]],
    ))
    rules.append(rule(
        "arlr2_sync_control_deactivate_others", 100,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(policy_on(),
            Eq(A("ctl", "action"), L("activate")),
            Eq(A("ctl", "status"), L("applied")),
            Not(Eq(A("m", "method_key"), A("ctl", "target_method_key"))),
            Not(Eq(A("m", "v2_deactivated_by_event"),
                   A("ctl", "event_key")))),
        [["set_attr", "m", "v2_withdrawn", 1.0],
         ["set_attr", "m", "v2_deactivated_by_event",
          term(A("ctl", "event_key"))]],
    ))

    # 2. Scoped relevant-lineage method validation.
    rules.append(rule(
        "arlr2_mark_method_relevant_valid", 60,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(service_on(),
            Not(Eq(A("m", "v2_reuse_valid"), L(1.0))),
            method_relevant_valid()),
        [["set_attr", "m", "v2_reuse_valid", 1.0],
         ["set_attr", "m", "v2_reuse_reason",
          "valid_relevant_lineage_experiments_append_ignored"],
         ["set_attr", "m", "v2_relevance_basis",
          "own_evidence_capability_rules_guards_calibration_and_worker"]],
    ))
    rules.append(rule(
        "arlr2_invalidate_method_not_eligible", 61,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(service_on(),
            Not(Eq(A("m", "v2_reuse_valid"), L(0.0))),
            Not(method_base_eligible())),
        [["set_attr", "m", "v2_reuse_valid", 0.0],
         ["set_attr", "m", "v2_reuse_reason",
          "method_withdrawn_or_not_adopted"]],
    ))
    rules.append(rule(
        "arlr2_invalidate_method_worker_changed", 61,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(service_on(),
            Not(Eq(A("m", "v2_reuse_valid"), L(0.0))),
            method_base_eligible(),
            Not(Eq(A("m", "worker_sha256"), A("src", "worker_sha256")))),
        [["set_attr", "m", "v2_reuse_valid", 0.0],
         ["set_attr", "m", "v2_reuse_reason",
          "worker_lineage_changed_requires_reverification"]],
    ))
    rules.append(rule(
        "arlr2_invalidate_method_evidence_or_rules", 61,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(service_on(),
            Not(Eq(A("m", "v2_reuse_valid"), L(0.0))),
            method_base_eligible(),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Not(And(
                evidence_records_ok(A("m", "evidence_first")),
                evidence_records_ok(A("m", "evidence_second"))))),
        [["set_attr", "m", "v2_reuse_valid", 0.0],
         ["set_attr", "m", "v2_reuse_reason",
          "relevant_method_evidence_or_rules_changed"]],
    ))
    rules.append(rule(
        "arlr2_invalidate_method_lineage", 61,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(service_on(),
            Not(Eq(A("m", "v2_reuse_valid"), L(0.0))),
            method_base_eligible(),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            evidence_records_ok(A("m", "evidence_first")),
            evidence_records_ok(A("m", "evidence_second")),
            Not(And(
                evidence_lineage_ok(A("m", "evidence_first"), "first"),
                evidence_lineage_ok(A("m", "evidence_second"), "second"),
                evidence_distinct()))),
        [["set_attr", "m", "v2_reuse_valid", 0.0],
         ["set_attr", "m", "v2_reuse_reason",
          "relevant_calibration_guard_or_plan_lineage_changed"]],
    ))

    # 3. Fresh target gating only when a relevant-lineage method exists.
    d0 = fresh("gd0")
    rules.append(rule(
        "arlr2_mark_problem_method_gated", 62,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Not(Eq(A("prob", "reuse2_gate_done"), L(1.0))),
            Eq(A("m", "v2_reuse_valid"), L(1.0)),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            target_problem_disjoint("m", "prob"),
            Exists(
                NodesOfType(DESIGN_TYPE), d0,
                And(Eq(A(d0, "problem_key"), A("prob", "problem_key")),
                    Eq(A(d0, "problem_scope"), L("real")),
                    Eq(A(d0, "executed"), L(0.0)),
                    Eq(A(d0, "judged"), L(0.0)),
                    Eq(A(d0, "selected"), L(0.0)),
                    no_design_observation(d0)))),
        [["set_attr", "prob", "reuse2_gate_done", 1.0],
         ["set_attr", "prob", "reuse2_phase", "method_gated"]],
    ))
    rules.append(rule(
        "arlr2_gate_fresh_design_for_method", 63,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_refinement_source", "src"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_gated")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "problem_scope"), L("real")),
            Eq(A("d", "executable"), L(1.0)),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            Not(Eq(A("d", "reuse2_gated"), L(1.0))),
            Not(Eq(A("d", "reuse2_released"), L(1.0))),
            no_design_observation("d")),
        [["set_attr", "d", "executable", 0.0],
         ["set_attr", "d", "reuse2_gated", 1.0],
         ["set_attr", "d", "reuse2_gate_reason",
          "awaiting_method_guided_selection"]],
    ))
    cd = fresh("covered_d")
    rules.append(rule(
        "arlr2_release_design_no_applicable_method", 64,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_refinement_source", "src"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_gated")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "reuse2_gated"), L(1.0)),
            Not(Eq(A("d", "reuse2_released"), L(1.0))),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Or(Eq(A("prob", "guards_ok"), L(0.0)),
               Not(Exists(
                   NodesOfType(DESIGN_TYPE), cd,
                   And(Eq(A(cd, "problem_key"), A("prob", "problem_key")),
                       Eq(A(cd, "reuse2_gated"), L(1.0)),
                       Eq(A(cd, "signature_stamped"), L(1.0)),
                       Eq(A(cd, "selected"), L(0.0)),
                       Eq(A(cd, "executed"), L(0.0)),
                       Eq(A(cd, "judged"), L(0.0)),
                       valid_method_covers("prob", cd)))))),
        [["set_attr", "d", "executable", 1.0],
         ["set_attr", "d", "reuse2_released", 1.0],
         ["set_attr", "d", "reuse2_deferred", 0.0],
         ["set_attr", "d", "reuse2_gate_reason", term(IfThenElse(
             Eq(A("prob", "guards_ok"), L(0.0)),
             L("released_guard_failure_original_discovery"),
             L("released_no_applicable_method_original_discovery")))]],
    ))
    unrel = fresh("unrel")
    rules.append(rule(
        "arlr2_mark_problem_original_discovery", 65,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_gated")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Not(Exists(
                Neighbours("prob", "has_probe_design"), unrel,
                And(Eq(A(unrel, "problem_key"), A("prob", "problem_key")),
                    Eq(A(unrel, "reuse2_gated"), L(1.0)),
                    Not(Eq(A(unrel, "reuse2_released"), L(1.0))),
                    Eq(A(unrel, "selected"), L(0.0)),
                    Eq(A(unrel, "executed"), L(0.0)),
                    Eq(A(unrel, "judged"), L(0.0)))))),
        [["set_attr", "prob", "reuse2_phase",
          "original_discovery_no_applicable_method"],
         ["set_attr", "prob", "reuse2_status",
          "original_discovery_no_applicable_method"],
         ["set_attr", "prob", "reuse2_no_applicable_reason", term(IfThenElse(
             Eq(A("prob", "guards_ok"), L(0.0)),
             L("guard_failure"),
             L("no_covered_candidate")))]],
    ))

    # 4. Method-guided selection before any candidate response.
    d2 = fresh("sel_d2")
    m2 = fresh("sel_m2")
    sel_existing = fresh("sel_existing")
    rules.append(rule(
        "arlr2_select_design_by_relevant_method", 73,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_gated")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "problem_scope"), L("real")),
            Eq(A("d", "reuse2_gated"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            no_design_observation("d"),
            Eq(A("m", "v2_reuse_valid"), L(1.0)),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Covers(A("m", "template"), A("d", "signature")),
            target_design_disjoint("m", "prob", "d"),
            Not(Exists(
                Neighbours("prob", "has_probe_design"), sel_existing,
                Eq(A(sel_existing, "selected"), L(1.0)))),
            Not(Exists(
                NodesOfType(DESIGN_TYPE), d2,
                And(Eq(A(d2, "problem_key"), A("prob", "problem_key")),
                    Eq(A(d2, "reuse2_gated"), L(1.0)),
                    Eq(A(d2, "signature_stamped"), L(1.0)),
                    Eq(A(d2, "selected"), L(0.0)),
                    Eq(A(d2, "executed"), L(0.0)),
                    Eq(A(d2, "judged"), L(0.0)),
                    Lt(A(d2, "design_key"), A("d", "design_key")),
                    valid_method_covers("prob", d2)))),
            Not(Exists(
                NodesOfType(METHOD_TYPE), m2,
                And(Eq(A(m2, "v2_reuse_valid"), L(1.0)),
                    Eq(A(m2, "worker_sha256"), A("src", "worker_sha256")),
                    Lt(A(m2, "method_key"), A("m", "method_key")),
                    Covers(A(m2, "template"), A("d", "signature")),
                    target_design_disjoint(m2, "prob", "d"))))),
        [["set_attr", "d", "selected", 1.0],
         ["set_attr", "d", "executable", 1.0],
         ["set_attr", "d", "reuse2_selected", 1.0],
         ["set_attr", "d", "reuse2_selection_reason",
          "method_covered_signature_before_response_measurement"],
         ["set_attr", "prob", "reuse2_phase", "method_selected"],
         ["set_attr", "prob", "reuse2_status", "method_selected"],
         ["set_attr", "prob", "reuse2_method_key",
          term(A("m", "method_key"))],
         ["set_attr", "prob", "reuse2_selected_design_key",
          term(A("d", "design_key"))],
         ["set_attr", "prob", "selection_status", "selected_by_method"],
         ["add_node", "dec", DECISION_TYPE, {
             "decision_key": term(StringConcat([
                 L("reuse2:"), A("prob", "problem_key"), L(":"),
                 A("d", "design_key"), L(":"), A("m", "method_key")])),
             "problem_key": term(A("prob", "problem_key")),
             "subject_key": term(A("prob", "subject_key")),
             "plan_key": term(A("prob", "plan_key")),
             "design_key": term(A("d", "design_key")),
             "operation_key": term(A("d", "operation_key")),
             "method_key": term(A("m", "method_key")),
             "method_kind": term(A("m", "kind")),
             "evidence_first": term(A("m", "evidence_first")),
             "evidence_second": term(A("m", "evidence_second")),
             "method_validation_reason": term(A("m", "v2_reuse_reason")),
             "method_worker_sha256": term(A("m", "worker_sha256")),
             "source_worker_sha256": term(A("src", "worker_sha256")),
             "method_experiments_sha256": term(
                 A("m", "experiments_sha256")),
             "source_experiments_sha256": term(
                 A("src", "experiments_sha256")),
             "upstream_experiments_delta": term(IfThenElse(
                 Not(Eq(A("m", "experiments_sha256"),
                        A("src", "experiments_sha256"))),
                 L(1.0), L(0.0))),
             "base_global_stale_guard_preserved": 1.0,
             "relevant_evidence_disjoint": 1.0,
             "response_free_pre_measurement": 1.0,
             "phase": "pre_measurement",
             "selection_basis":
                 "covers_calibrated_signature_relevant_lineage_only",
             "design_observations_at_selection": term(count_for_problem(
                 OBS_TYPE, "prob",
                 lambda cx: Eq(A(cx, "probe_kind"), L("design")))),
             "calibration_cost_probes": term(count_for_problem(
                 CALIB_TYPE, "prob",
                 lambda cx: Eq(A(cx, "judged"), L(1.0)))),
             "guard_cost_probes": term(count_for_problem(
                 GUARD_TYPE, "prob",
                 lambda cx: Eq(A(cx, "judged"), L(1.0)))),
             "scoring_cost_probes": term(count_for_problem(
                 SCORING_TYPE, "prob",
                 lambda cx: Eq(A(cx, "judged"), L(1.0)))),
             "design_candidates_total": term(count_for_problem(
                 DESIGN_TYPE, "prob",
                 lambda cx: Eq(A(cx, "problem_key"),
                               A("prob", "problem_key")))),
             "matched_candidates": term(count_for_problem(
                 DESIGN_TYPE, "prob",
                 lambda cx: And(
                     Eq(A(cx, "signature_stamped"), L(1.0)),
                     Eq(A(cx, "problem_key"), A("prob", "problem_key")),
                     Covers(A("m", "template"),
                            A(cx, "signature"))))),
             "status": "chosen",
             "provenance": "graph_v2_relevant_lineage_method_reuse",
         }]],
    ))
    rules.append(rule(
        "arlr2_defer_unselected_gated_designs", 74,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_selected")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "reuse2_gated"), L(1.0)),
            Not(Eq(A("d", "reuse2_released"), L(1.0))),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0)),
            Not(Eq(A("d", "reuse2_deferred"), L(1.0)))),
        [["set_attr", "d", "executable", 0.0],
         ["set_attr", "d", "reuse2_deferred", 1.0],
         ["set_attr", "d", "status",
          "deferred_unselected_by_method_v2"]],
    ))

    # 5. Failed method -> release alternatives for ordinary refinement.
    rules.append(rule(
        "arlr2_mark_method_failed_fallback", 75,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_selected")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "selected"), L(1.0)),
            Eq(A("d", "judged"), L(1.0)),
            Eq(A("d", "discriminating"), L(0.0)),
            Not(Eq(A("prob", "reuse2_failure_handled"), L(1.0)))),
        [["set_attr", "prob", "reuse2_failure_handled", 1.0],
         ["set_attr", "prob", "reuse2_phase",
          "discovery_fallback_after_failed_method"],
         ["set_attr", "prob", "reuse2_status",
          "method_failed_releasing_alternatives"],
         ["set_attr", "prob", "reuse2_failed_method_key",
          term(A("prob", "reuse2_method_key"))],
         ["set_attr", "prob", "selection_status",
          "method_failed_refining_alternatives"],
         ["add_node", "dec", DECISION_TYPE, {
             "decision_key": term(StringConcat([
                 L("reuse2-fallback:"), A("prob", "problem_key"), L(":"),
                 A("d", "design_key")])),
             "problem_key": term(A("prob", "problem_key")),
             "subject_key": term(A("prob", "subject_key")),
             "plan_key": term(A("prob", "plan_key")),
             "design_key": term(A("d", "design_key")),
             "operation_key": term(A("d", "operation_key")),
             "method_key": term(A("prob", "reuse2_method_key")),
             "method_worker_sha256": term(A("d", "worker_sha256")),
             "phase": "post_measurement_failed_method",
             "selection_basis": "failed_method_released_alternatives",
             "status": "method_failed_fallback",
             "provenance": "graph_v2_failed_method_alternative_refinement",
         }]],
    ))
    rules.append(rule(
        "arlr2_release_alternatives_after_failed_method", 76,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"),
               L("discovery_fallback_after_failed_method")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "reuse2_gated"), L(1.0)),
            Not(Eq(A("d", "reuse2_released"), L(1.0))),
            Eq(A("d", "selected"), L(0.0)),
            Eq(A("d", "executed"), L(0.0)),
            Eq(A("d", "judged"), L(0.0))),
        [["set_attr", "d", "executable", 1.0],
         ["set_attr", "d", "reuse2_released", 1.0],
         ["set_attr", "d", "reuse2_deferred", 0.0],
         ["set_attr", "d", "status", "proposed"],
         ["set_attr", "d", "reuse2_gate_reason",
          "released_after_failed_method_for_alternative_refinement"]],
    ))

    # 6. Explicit diagnosis close for intentionally unmeasured candidates.
    unfinished = fresh("unmeasured")
    rules.append(rule(
        "arlr2_finalize_method_selected_problem", 79,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"],
         ["agent", "has_refinement_diagnosis", "dg"]],
        And(policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "reuse2_phase"), L("method_selected")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "selected"), L(1.0)),
            Eq(A("d", "judged"), L(1.0)),
            Eq(A("d", "discriminating"), L(1.0)),
            Eq(A("dg", "subject_key"), A("prob", "subject_key")),
            Eq(A("dg", "classification"), L("supported")),
            Eq(A("dg", "status"), L("original_failure_quarantined")),
            Not(Eq(A("prob", "reuse2_completed"), L(1.0))),
            Not(Exists(
                Neighbours("prob", "has_probe_design"), unfinished,
                And(Eq(A(unfinished, "problem_key"),
                       A("prob", "problem_key")),
                    Eq(A(unfinished, "reuse2_gated"), L(1.0)),
                    Eq(A(unfinished, "selected"), L(0.0)),
                    Eq(A(unfinished, "executed"), L(0.0)),
                    Eq(A(unfinished, "judged"), L(0.0)),
                    Not(Eq(A(unfinished, "reuse2_deferred"),
                           L(1.0))))))),
        [["set_attr", "prob", "reuse2_phase", "method_completed"],
         ["set_attr", "prob", "reuse2_status", "completed"],
         ["set_attr", "prob", "reuse2_completed", 1.0],
         ["set_attr", "prob", "reuse2_diagnostic_gain",
          term(A("d", "discriminating"))],
         ["set_attr", "prob", "reuse2_outcome_key",
          term(A("d", "design_key"))],
         ["set_attr", "prob", "reuse2_task_success_inferred", 0.0],
         ["set_attr", "prob", "selection_status",
          "selected_by_method_measured"],
         ["set_attr", "dg", "status", "unidentifiable_deferred"],
         ["set_attr", "dg", "category",
          "unidentifiable_under_partial_method_guided_measurement"],
         ["set_attr", "dg", "reason_key",
          "intentionally_unmeasured_candidates_after_method_selection"],
         ["set_attr", "dg", "missing_observation",
          "remaining candidate discriminator probes intentionally deferred after method-guided selection"],
         ["set_attr", "dg", "testability_established", 0.0],
         ["set_attr", "dg", "feedback_eligible", 0.0],
         ["set_attr", "dg", "original_failure_preserved", 1.0],
         ["set_attr", "dg", "problem_key",
          term(A("prob", "problem_key"))],
         ["set_attr", "dg", "v2_method_guided_deferral", 1.0]],
    ))

    return {
        "id": SEED_ID,
        "version": VERSION,
        "depends_on": [],
        "area": SEED_ID,
        "description": (
            "Additive v2 live refinement method reuse: scoped relevant-lineage "
            "method validation (own evidence, capability/operations, guards, "
            "current calibration/scoring lineage and worker checkpoint), "
            "pre-measurement method-guided selection on fresh real temporal "
            "problems, original bounded discovery fallback with no applicable "
            "method, alternative refinement after a failed method, and "
            "explicit diagnosis deferral when candidates stay intentionally "
            "unmeasured."),
        "microtheory": {
            "name": SEED_ID,
            "description": (
                "Scoped live method reuse on copies of unmigrated gen-2 "
                "refinement state; no held-out key, operation/family name or "
                "answer literal."),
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
