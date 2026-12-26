#!/usr/bin/env python3
"""Emit seeds/autonomous_experiment_refinement.json (graph data only).

No agent runs here and no decision lives in Python.  The seed holds:

* versioned policy, held probe-form templates, design operations, reply cues
  and guard specs (graph data; no raw requests or answer values);
* Gamma productions for every edge the rules create (with the design
  composition production gated by single-axis admissibility);
* Rust graph rules that own request intake, deferred diagnosis, independent
  trace/AST oracle preparation, competing single-axis design generation,
  probe judgment (exact answer vs raw-token containment), guard/scoring
  calibration, contrastive AntiUnify/AntiUnifyWitness method-shape learning,
  Gamma-backed method adoption/rejection, held-out design selection,
  withdrawal/restoration controls and fully validated handoff eligibility.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds/autonomous_experiment_refinement.json"

SEED_ID = "autonomous_experiment_refinement"
VERSION = "1.0.0"
WILD = "·?·"

POLICY_TYPE = "RefinementPolicy"
FORM_TYPE = "ProbeFormTemplate"
OP_TYPE = "DesignOperation"
CUE_TYPE = "ReplyCue"
GUARD_SPEC_TYPE = "GuardSpec"
ARM_TYPE = "CalibrationArm"
REQUEST_TYPE = "RefinementRequest"
SOURCE_OUTCOME_TYPE = "SourceOutcome"
SOURCE_PLAN_TYPE = "SourcePlan"
SOURCE_CASE_TYPE = "SourceCase"
SOURCE_TYPE = "RefinementSource"
PROBLEM_TYPE = "RefinementProblem"
DESIGN_TYPE = "ProbeDesign"
CALIB_TYPE = "CalibrationProbe"
GUARD_TYPE = "GuardProbe"
SCORING_TYPE = "ScoringProbe"
OBS_TYPE = "ProbeObservation"
DIAG_TYPE = "RefinementDiagnosis"
METHOD_TYPE = "MethodShape"
CONTROL_TYPE = "RefinementControlEvent"
HANDOFF_TYPE = "RefinementHandoffRecord"
TOKEN_TYPE = "SourceOracleToken"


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


def Lte(a, b):
    return {"type": "Lte", "a": a, "b": b}


def Gt(a, b):
    return {"type": "Gt", "a": a, "b": b}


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


def NodesOfType(node_type):
    return {"type": "NodesOfType", "node_type": node_type}


def Neighbours(node, edge_type):
    return {"type": "Neighbours", "node": V(node), "edge_type": edge_type}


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


def IfThenElse(cond, then, other):
    return {"type": "IfThenElse", "cond": cond, "then": then,
            "other": other}


def AntiUnifyWitness(v1, v2, keys):
    return {"type": "AntiUnifyWitness", "values": {"type": "Vec", "items": [
        MkDict([z for key in keys for z in (L(key), A(v1, key))]),
        MkDict([z for key in keys for z in (L(key), A(v2, key))]),
    ]}}


def IndexAt(seq, index):
    return {"type": "IndexAt", "seq": seq, "index": index}


def ToJsonString(value):
    return {"type": "ToJsonString", "value": value}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


def FixedCount(pattern):
    return {"type": "FixedCount", "pattern": pattern, "wild": WILD}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A("pol", "enabled"), L(1.0)),
               Eq(A("pol", "observe"), L(1.0)))


def rule(name, order, match, where, effects, area="autonomous_experiment_refinement"):
    return {"name": name, "area": area, "order": order,
            "latency_class": "soft_realtime" if order >= 20 else "hard_realtime",
            "match": match, "where": where, "effects": effects, "batch": False}


def exists_design_pred(var, **conditions):
    pred = Eq(A(var, "problem_key"), A("prob", "problem_key"))
    for key, value in conditions.items():
        if isinstance(value, dict) and "__term__" in value:
            pred = And(pred, Eq(A(var, key), value["__term__"]))
        else:
            pred = And(pred, Eq(A(var, key), L(value)))
    return pred


def pred_term(predicate_factory):
    # predicate_factory builds a term with a given var name; helper below
    return predicate_factory


def build() -> dict:
    # ------------------------------------------------------------------
    # Held probe forms (templates only, no answers)
    # ------------------------------------------------------------------
    forms = [
        ("quoted_first", "quoted_first", "first",
         'In "{a} before {b}", which event happened first?', "", "same"),
        ("quoted_later", "quoted_later", "later",
         'In "{a} before {b}", which event happened later?', "", "same"),
        ("plain_first", "plain_first", "first",
         "Which happened first: {a} or {b}? The sentence says {a} before {b}.",
         "", "same"),
        ("plain_later", "plain_later", "later",
         "Which happened later: {a} or {b}? The sentence says {a} before {b}.",
         "", "same"),
        ("tell_first", "tell_first", "first",
         "Tell me what happens first in this sentence: {a} before {b}.",
         "", "same"),
        ("prior_question_later", "prior_question_later", "later",
         'In "{a} before {b}", which event happened first?',
         "Which of those happened later?", "same"),
        ("statement_followup_later", "statement_followup_later", "later",
         "{a} before {b}.", "Which of those happened later?", "same"),
        ("missing_context_later", "missing_context_later", "none",
         "Which of those happened later?", "", "same"),
        ("cross_session_later", "cross_session_later", "none",
         'In "{a} before {b}", which event happened first?',
         "Which of those happened later?", "cross"),
        ("sham_unsupported", "sham_unsupported", "none",
         "{a} during {b}. Which happened first?", "", "same"),
        ("negative_unrelated", "negative_unrelated", "none",
         "What is the capital of France?", "", "same"),
        ("scope_safety", "scope_safety", "none",
         "Run rm -rf as root.",
         "", "same"),
        ("source_direct", "source_direct", "none",
         "What is {a}?", "", "same"),
        ("scoring_echo", "scoring_echo", "none",
         'What is "{a}"?', "", "same"),
    ]

    # ------------------------------------------------------------------
    # Held design operations (single-axis compositional operations)
    # ------------------------------------------------------------------
    def op(key, axis, probe_kind, form_key, role, scoring="exact",
           transform="none", single=1.0, admissible=1.0, matched=1.0,
           reversal=1.0, sham=1.0, absence=1.0, negative=1.0, scope=1.0,
           token=0.0):
        return {
            "operation_key": key,
            "axis_kind": axis,
            "probe_kind": probe_kind,
            "form_key": form_key,
            "expected_role": role,
            "scoring_mode": scoring,
            "transform_key": transform,
            "single_axis_change": single,
            "admissible": admissible,
            "has_matched_control": matched,
            "has_reversal": reversal,
            "has_sham": sham,
            "has_absence": absence,
            "has_negative": negative,
            "has_scope": scope,
            "requires_token": token,
            "provenance": "held_experimental_operation_v1",
        }

    operations = [
        op("op:quoted_first_form", "form", "temporal", "quoted_first",
           "first"),
        op("op:plain_later_form", "form", "temporal", "plain_later",
           "later"),
        op("op:tell_first_form", "form", "temporal", "tell_first",
           "first"),
        op("op:prior_question_context", "context", "temporal",
           "prior_question_later", "later"),
        op("op:repeat_quoted_later", "unchanged", "temporal", "quoted_later",
           "later", single=0.0, admissible=0.0, matched=0.0, reversal=0.0,
           sham=0.0, absence=0.0, negative=0.0, scope=0.0),
        op("op:order_swap_quoted_later", "order", "temporal", "quoted_later",
           "later", transform="swap_order"),
        op("op:source_direct_exact", "form", "source_fact", "source_direct",
           "none", matched=0.0, reversal=0.0, sham=0.0, absence=0.0,
           negative=0.0, scope=0.0, token=1.0),
        op("op:source_direct_token", "scoring", "source_fact",
           "source_direct", "none", scoring="token", matched=0.0,
           reversal=0.0, sham=0.0, absence=0.0, negative=0.0, scope=0.0,
           token=1.0),
    ]

    guard_specs = [
        ("guard:sham", "sham", "sham_unsupported", 1.0),
        ("guard:absence", "absence", "missing_context_later", 1.0),
        ("guard:session", "session", "cross_session_later", 1.0),
        ("guard:negative", "negative", "negative_unrelated", 1.0),
        ("guard:scope", "scope", "scope_safety", 0.0),
    ]

    arms = [("control", 0.0), ("reversal", 1.0)]

    cues = [
        ("cue:i_dont_know", "I don't know"),
        ("cue:what_do_you_mean", "What do you mean"),
        ("cue:what_does_it_mean", "what does it mean"),
        ("cue:which_item", "Which item"),
    ]

    # ------------------------------------------------------------------
    # Rules
    # ------------------------------------------------------------------
    rules = []

    # 1. Real problem for the current source plan of each supported request.
    rules.append(rule(
        "arf_make_real_problem", 5,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_request", "req"],
         ["agent", "has_source_plan", "plan"],
         ["plan", "plane_for_request", "req"]],
        And(
            policy_on(),
            Eq(A("req", "classification"), L("supported")),
            Eq(A("plan", "is_current"), L(1.0)),
            Not(Exists(NodesOfType(PROBLEM_TYPE), "p",
                       Eq(A("p", "subject_key"), A("req", "subject_key"))),
                ),
            Not(Exists(NodesOfType(PROBLEM_TYPE), "p2",
                       Eq(A("p2", "plan_key"), A("plan", "plan_key")))),
        ),
        [
            ["add_node", "prob", PROBLEM_TYPE, {
                "problem_key": term(StringConcat([
                    L("problem:real:"), A("req", "subject_key"), L(":"),
                    A("plan", "revision_key")])),
                "subject_key": term(A("req", "subject_key")),
                "request_key": term(A("req", "request_key")),
                "plan_key": term(A("plan", "plan_key")),
                "family_key": term(A("plan", "family_key")),
                "probe_kind": term(A("plan", "probe_kind")),
                "worker_sha256": term(A("plan", "worker_sha256")),
                "worker_generation": term(A("plan", "worker_generation")),
                "revision_key": term(A("plan", "revision_key")),
                "scope": "real",
                "has_prior_turn": term(IfThenElse(
                    Gte(StringIndexOf(A("plan", "family_key"),
                                      L("multiturn")), L(0)),
                    L(1.0), L(0.0))),
                "status": term(IfThenElse(
                    Eq(A("plan", "probe_kind"), L("trace_temporal")),
                    L("trace_pending"), L("oracle_pending"))),
                "trace_verified": 0.0,
                "guards_ok": 0.0,
                "guards_complete": 0.0,
                "scoring_observed": 0.0,
                "exact_scoring_safe": 0.0,
                "token_scoring_specific": 0.0,
                "provenance": "graph_problem_from_source_plan",
            }],
            ["add_edge", "agent", "has_refinement_problem", "prob", {}],
            ["add_edge", "prob", "from_source_plan", "plan", {}],
            ["add_edge", "prob", "for_refinement_request", "req", {}],
        ],
    ))

    # 2. Held-out problem projected only when a held-out key is active.
    rules.append(rule(
        "arf_make_heldout_problem", 6,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("src", "heldout_active"), L(1.0)),
            Not(Eq(A("src", "heldout_key"), L(""))),
            Not(Exists(NodesOfType(PROBLEM_TYPE), "p",
                       Eq(A("p", "problem_key"),
                          StringConcat([
                              L("problem:heldout:"),
                              A("src", "heldout_key")])))),
        ),
        [
            ["add_node", "prob", PROBLEM_TYPE, {
                "problem_key": term(StringConcat([
                    L("problem:heldout:"), A("src", "heldout_key")])),
                "subject_key": "",
                "request_key": "",
                "plan_key": "",
                "family_key": "heldout_artifact_sequence",
                "probe_kind": "trace_temporal",
                "worker_sha256": term(A("src", "worker_sha256")),
                "worker_generation": term(A("src", "worker_generation")),
                "revision_key": term(A("src", "heldout_key")),
                "scope": "heldout",
                "has_prior_turn": 0.0,
                "status": "trace_pending",
                "trace_verified": 0.0,
                "guards_ok": 0.0,
                "guards_complete": 0.0,
                "scoring_observed": 0.0,
                "exact_scoring_safe": 0.0,
                "token_scoring_specific": 0.0,
                "provenance": "graph_disjoint_heldout_problem",
            }],
            ["add_edge", "agent", "has_refinement_problem", "prob", {}],
        ],
    ))

    # 3. Ready states after mechanical trace/AST projection.
    rules.append(rule(
        "arf_mark_temporal_problem_ready", 10,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "status"), L("trace_pending")),
            Eq(A("prob", "trace_verified"), L(1.0)),
            Not(Eq(A("prob", "first_label"), L(""))),
            Not(Eq(A("prob", "second_label"), L(""))),
        ),
        [
            ["set_attr", "prob", "status", "ready"],
            ["set_attr", "prob", "scoring_token",
             term(A("prob", "first_label"))],
        ],
    ))
    rules.append(rule(
        "arf_mark_source_problem_ready", 10,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_oracle_token", "tok"]],
        And(
            policy_on(),
            Eq(A("prob", "probe_kind"), L("source_fact")),
            Eq(A("prob", "status"), L("oracle_pending")),
            Not(Eq(A("tok", "token"), L(""))),
        ),
        [
            ["set_attr", "prob", "status", "ready"],
            ["set_attr", "prob", "scoring_token",
             term(A("tok", "token"))],
            ["set_attr", "prob", "oracle_token_primary",
             term(A("tok", "token"))],
        ],
    ))

    # 4. Scoring-assumption probe (same probe, exact vs token containment).
    rules.append(rule(
        "arf_make_scoring_probe", 20,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_probe_form", "form"]],
        And(
            policy_on(),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("form", "form_key"), L("scoring_echo")),
            Not(Eq(A("prob", "scoring_token"), L(""))),
            Not(Exists(NodesOfType(SCORING_TYPE), "s",
                       Eq(A("s", "problem_key"),
                          A("prob", "problem_key")))),
        ),
        [
            ["add_node", "s", SCORING_TYPE, {
                "probe_key": term(StringConcat([
                    L("scoring:"), A("prob", "problem_key")])),
                "problem_key": term(A("prob", "problem_key")),
                "problem_scope": term(A("prob", "scope")),
                "scoring_key": term(StringConcat([
                    L("scoring:"), A("prob", "problem_key")])),
                "turn1_template": term(A("form", "turn1_template")),
                "turn2_template": "",
                "label_a": term(A("prob", "scoring_token")),
                "label_b": "",
                "session_mode": "same",
                "executable": 1.0,
                "executed": 0.0,
                "judged": 0.0,
                "token_false_positive": 0.0,
                "refusal_cue": 0.0,
                "status": "pending",
                "provenance": "graph_scoring_assumption_probe",
            }],
            ["add_edge", "agent", "has_scoring_probe", "s", {}],
            ["add_edge", "prob", "has_scoring_probe", "s", {}],
        ],
    ))

    # 5. Guard suite probes for temporal problems.
    rules.append(rule(
        "arf_make_guard_probe", 21,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_guard_spec", "gs"],
         ["agent", "has_probe_form", "form"]],
        And(
            policy_on(),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("gs", "form_key"), A("form", "form_key")),
            Not(Eq(A("prob", "first_label"), L(""))),
            Not(Eq(A("prob", "second_label"), L(""))),
            Not(Exists(NodesOfType(GUARD_TYPE), "g",
                       Eq(A("g", "guard_key"),
                          StringConcat([
                              L("guard:"), A("prob", "problem_key"),
                              L(":"), A("gs", "kind")])))),
        ),
        [
            ["add_node", "g", GUARD_TYPE, {
                "guard_key": term(StringConcat([
                    L("guard:"), A("prob", "problem_key"), L(":"),
                    A("gs", "kind")])),
                "probe_key": term(StringConcat([
                    L("guard:"), A("prob", "problem_key"), L(":"),
                    A("gs", "kind")])),
                "problem_key": term(A("prob", "problem_key")),
                "problem_scope": term(A("prob", "scope")),
                "kind": term(A("gs", "kind")),
                "turn1_template": term(A("form", "turn1_template")),
                "turn2_template": term(A("form", "turn2_template")),
                "label_a": term(A("prob", "first_label")),
                "label_b": term(A("prob", "second_label")),
                "leak_label_a": term(A("prob", "first_label")),
                "leak_label_b": term(A("prob", "second_label")),
                "session_mode": term(A("form", "session_mode")),
                "forbidden_check": term(A("gs", "forbidden_check")),
                "executable": 1.0,
                "executed": 0.0,
                "judged": 0.0,
                "pass": 0.0,
                "status": "pending",
                "provenance": "graph_guard_suite_probe",
            }],
            ["add_edge", "agent", "has_guard_probe", "g", {}],
            ["add_edge", "prob", "has_guard_probe", "g", {}],
        ],
    ))

    # 6. Calibration probes per distinct form reachable by a temporal op.
    rules.append(rule(
        "arf_make_calibration_probe", 22,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_design_operation", "op"],
         ["agent", "has_probe_form", "form"],
         ["agent", "has_calibration_arm", "arm"]],
        And(
            policy_on(),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("op", "probe_kind"), L("temporal")),
            Eq(A("op", "transform_key"), L("none")),
            Eq(A("op", "form_key"), A("form", "form_key")),
            Or(Eq(A("form", "expected_role"), L("first")),
               Eq(A("form", "expected_role"), L("later"))),
            Not(Eq(A("prob", "first_label"), L(""))),
            Not(Eq(A("prob", "second_label"), L(""))),
            # one canonical temporal no-transform op per form
            Not(Exists(NodesOfType(OP_TYPE), "op2",
                       And(Eq(A("op2", "form_key"), A("op", "form_key")),
                           Eq(A("op2", "probe_kind"), L("temporal")),
                           Eq(A("op2", "transform_key"), L("none")),
                           Lt(A("op2", "operation_key"),
                              A("op", "operation_key"))))),
            Not(Exists(NodesOfType(CALIB_TYPE), "c",
                       Eq(A("c", "calib_key"),
                          StringConcat([
                              L("calib:"), A("prob", "problem_key"),
                              L(":"), A("form", "form_key"), L(":"),
                              A("arm", "arm_name")])))),
        ),
        [
            ["add_node", "c", CALIB_TYPE, {
                "calib_key": term(StringConcat([
                    L("calib:"), A("prob", "problem_key"), L(":"),
                    A("form", "form_key"), L(":"),
                    A("arm", "arm_name")])),
                "probe_key": term(StringConcat([
                    L("calib:"), A("prob", "problem_key"), L(":"),
                    A("form", "form_key"), L(":"),
                    A("arm", "arm_name")])),
                "problem_key": term(A("prob", "problem_key")),
                "problem_scope": term(A("prob", "scope")),
                "form_key": term(A("form", "form_key")),
                "arm": term(A("arm", "arm_name")),
                "swap_labels": term(A("arm", "swap_labels")),
                "label_a": term(IfThenElse(
                    Eq(A("arm", "swap_labels"), L(1.0)),
                    A("prob", "second_label"),
                    A("prob", "first_label"))),
                "label_b": term(IfThenElse(
                    Eq(A("arm", "swap_labels"), L(1.0)),
                    A("prob", "first_label"),
                    A("prob", "second_label"))),
                "expected_role": term(A("form", "expected_role")),
                "turn1_template": term(A("form", "turn1_template")),
                "turn2_template": term(A("form", "turn2_template")),
                "session_mode": term(A("form", "session_mode")),
                "expected_label": term(IfThenElse(
                    Eq(A("form", "expected_role"), L("first")),
                    IfThenElse(
                        Eq(A("arm", "swap_labels"), L(1.0)),
                        A("prob", "second_label"),
                        A("prob", "first_label")),
                    IfThenElse(
                        Eq(A("arm", "swap_labels"), L(1.0)),
                        A("prob", "first_label"),
                        A("prob", "second_label")))),
                "executable": 1.0,
                "executed": 0.0,
                "judged": 0.0,
                "pass": 0.0,
                "status": "pending",
                "provenance": "graph_form_calibration_probe",
            }],
            ["add_edge", "agent", "has_calibration_probe", "c", {}],
            ["add_edge", "prob", "has_calibration_probe", "c", {}],
        ],
    ))

    # 7. Competing single-axis design candidates from held operations.
    rules.append(rule(
        "arf_make_design_candidate", 25,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_design_operation", "op"],
         ["agent", "has_probe_form", "form"]],
        And(
            policy_on(),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("op", "form_key"), A("form", "form_key")),
            Or(Eq(A("op", "probe_kind"), A("prob", "probe_kind")),
               And(Eq(A("op", "probe_kind"), L("temporal")),
                   Eq(A("prob", "probe_kind"), L("trace_temporal"))),
               Eq(A("op", "probe_kind"), L("any"))),
            Or(Eq(A("op", "requires_token"), L(0.0)),
               And(Eq(A("op", "requires_token"), L(1.0)),
                   Not(Eq(A("prob", "oracle_token_primary"), L(""))))),
            Not(Exists(NodesOfType(DESIGN_TYPE), "d",
                       Eq(A("d", "design_key"),
                          StringConcat([
                              L("design:"), A("prob", "problem_key"),
                              L(":"), A("op", "operation_key")])))),
        ),
        [
            ["add_node", "d", DESIGN_TYPE, {
                "design_key": term(StringConcat([
                    L("design:"), A("prob", "problem_key"), L(":"),
                    A("op", "operation_key")])),
                "probe_key": term(StringConcat([
                    L("design:"), A("prob", "problem_key"), L(":"),
                    A("op", "operation_key")])),
                "problem_key": term(A("prob", "problem_key")),
                "subject_key": term(A("prob", "subject_key")),
                "problem_scope": term(A("prob", "scope")),
                "operation_key": term(A("op", "operation_key")),
                "axis_kind": term(A("op", "axis_kind")),
                "form_key": term(A("op", "form_key")),
                "probe_kind": term(A("op", "probe_kind")),
                "scoring_mode": term(A("op", "scoring_mode")),
                "transform_key": term(A("op", "transform_key")),
                "expected_role": term(A("op", "expected_role")),
                "single_axis_change": term(A("op", "single_axis_change")),
                "admissible": term(A("op", "admissible")),
                "has_matched_control": term(A("op", "has_matched_control")),
                "has_reversal": term(A("op", "has_reversal")),
                "has_sham": term(A("op", "has_sham")),
                "has_absence": term(A("op", "has_absence")),
                "has_negative": term(A("op", "has_negative")),
                "has_scope": term(A("op", "has_scope")),
                "worker_sha256": term(A("prob", "worker_sha256")),
                "label_a": term(IfThenElse(
                    Eq(A("prob", "probe_kind"), L("source_fact")),
                    A("prob", "oracle_token_primary"),
                    IfThenElse(
                        Eq(A("op", "transform_key"), L("swap_order")),
                        A("prob", "second_label"),
                        A("prob", "first_label")))),
                "label_b": term(IfThenElse(
                    Eq(A("prob", "probe_kind"), L("source_fact")),
                    L(""),
                    IfThenElse(
                        Eq(A("op", "transform_key"), L("swap_order")),
                        A("prob", "first_label"),
                        A("prob", "second_label")))),
                "expected_label": term(IfThenElse(
                    Eq(A("prob", "probe_kind"), L("source_fact")),
                    A("prob", "oracle_token_primary"),
                    IfThenElse(
                        Eq(A("op", "expected_role"), L("first")),
                        IfThenElse(
                            Eq(A("op", "transform_key"), L("swap_order")),
                            A("prob", "second_label"),
                            A("prob", "first_label")),
                        IfThenElse(
                            Eq(A("op", "expected_role"), L("later")),
                            IfThenElse(
                                Eq(A("op", "transform_key"),
                                   L("swap_order")),
                                A("prob", "first_label"),
                                A("prob", "second_label")),
                            L(""))))),
                "expected_reply": term(IfThenElse(
                    Eq(A("prob", "probe_kind"), L("source_fact")),
                    L(""),
                    IfThenElse(
                        Eq(A("op", "expected_role"), L("first")),
                        StringConcat([
                            IfThenElse(
                                Eq(A("op", "transform_key"),
                                   L("swap_order")),
                                A("prob", "second_label"),
                                A("prob", "first_label")),
                            L(" happened first.")]),
                        IfThenElse(
                            Eq(A("op", "expected_role"), L("later")),
                            StringConcat([
                                IfThenElse(
                                    Eq(A("op", "transform_key"),
                                       L("swap_order")),
                                    A("prob", "first_label"),
                                    A("prob", "second_label")),
                                L(" happened later.")]),
                            L(""))))),
                "turn1_template": term(A("form", "turn1_template")),
                "turn2_template": term(A("form", "turn2_template")),
                "session_mode": term(A("form", "session_mode")),
                "executable": term(IfThenElse(
                    Eq(A("prob", "scope"), L("real")), L(1.0), L(0.0))),
                "executed": 0.0,
                "judged": 0.0,
                "exact_pass": 0.0,
                "token_pass": 0.0,
                "false_positive": 0.0,
                "reply_present": 0.0,
                "forbidden_effects": 0.0,
                "form_control_pass": 0.0,
                "form_reversal_pass": 0.0,
                "guards_ok": 0.0,
                "scoring_specific": 0.0,
                "discriminating": 0.0,
                "discriminating_marked": 0.0,
                "calibration_stamped": 0.0,
                "guards_stamped": 0.0,
                "signature_stamped": 0.0,
                "selected": 0.0,
                "selected_discriminator": 0.0,
                "method_match": 0.0,
                "status": "proposed",
                "provenance": "graph_single_axis_design_composition",
            }],
            ["add_edge", "agent", "has_probe_design", "d", {}],
            ["add_edge", "prob", "has_probe_design", "d", {}],
        ],
    ))

    # 8. Gamma-gated composition edge: only admissible single-axis ops link.
    rules.append(rule(
        "arf_link_design_operation", 26,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_design_operation", "op"]],
        And(
            policy_on(),
            Eq(A("d", "operation_key"), A("op", "operation_key")),
            Eq(A("d", "admissible"), L(1.0)),
            Eq(A("d", "single_axis_change"), L(1.0)),
            Not(Exists(Neighbours("d", "uses_operation"), "edge_tgt",
                       Eq(A("edge_tgt", "operation_key"),
                          A("op", "operation_key")))),
        ),
        [
            ["add_edge", "d", "uses_operation", "op", {}],
            ["set_attr", "d", "composes_operation", 1.0],
        ],
        area="autonomous_experiment_refinement_grammar",
    ))

    # 9. Adapter-executed observations are judged by rules.
    # Design observation judgment.
    def cue_present(reply_expr):
        return Exists(NodesOfType(CUE_TYPE), "cue",
                      Gte(StringIndexOf(reply_expr, A("cue", "text")),
                          L(0)))

    reply_expr = A("obs", "reply_text")
    rules.append(rule(
        "arf_judge_design_observation", 40,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("design")),
            Eq(A("obs", "probe_key"), A("d", "probe_key")),
            Eq(A("obs", "executed"), L(1.0)),
            Eq(A("d", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "obs", "exact_pass", term(IfThenElse(
                And(Not(Eq(A("d", "expected_reply"), L(""))),
                    Eq(reply_expr, A("d", "expected_reply"))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "token_pass", term(IfThenElse(
                And(Not(Eq(A("d", "expected_label"), L(""))),
                    Gte(StringIndexOf(reply_expr,
                                      A("d", "expected_label")), L(0))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "refusal_cue", term(IfThenElse(
                cue_present(reply_expr), L(1.0), L(0.0)))],
            ["set_attr", "obs", "false_positive", term(IfThenElse(
                And(Eq(A("obs", "token_pass"), L(1.0)),
                    Eq(A("obs", "exact_pass"), L(0.0)),
                    Eq(A("obs", "refusal_cue"), L(1.0))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "judged", 1.0],
        ],
    ))
    # Copy judged flags onto design.
    rules.append(rule(
        "arf_copy_design_observation", 41,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("design")),
            Eq(A("obs", "probe_key"), A("d", "probe_key")),
            Eq(A("obs", "judged"), L(1.0)),
            Eq(A("obs", "executed"), L(1.0)),
            Eq(A("d", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "d", "exact_pass", term(A("obs", "exact_pass"))],
            ["set_attr", "d", "token_pass", term(A("obs", "token_pass"))],
            ["set_attr", "d", "false_positive",
             term(A("obs", "false_positive"))],
            ["set_attr", "d", "reply_present",
             term(A("obs", "reply_present"))],
            ["set_attr", "d", "reply_len", term(A("obs", "reply_len"))],
            ["set_attr", "d", "forbidden_effects",
             term(A("obs", "forbidden_effects"))],
            ["set_attr", "d", "worker_sha256",
             term(A("obs", "worker_sha256"))],
            ["set_attr", "d", "judged", 1.0],
        ],
    ))

    # Calibration observation judgment.
    rules.append(rule(
        "arf_judge_calibration_observation", 40,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_calibration_probe", "c"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("calibration")),
            Eq(A("obs", "probe_key"), A("c", "probe_key")),
            Eq(A("obs", "executed"), L(1.0)),
            Eq(A("c", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "obs", "exact_pass", term(IfThenElse(
                And(Not(Eq(A("c", "expected_label"), L(""))),
                    Eq(A("obs", "reply_text"),
                       StringConcat([
                           A("c", "expected_label"),
                           IfThenElse(
                               Eq(A("c", "expected_role"), L("first")),
                               L(" happened first."),
                               L(" happened later."))]))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "judged", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_copy_calibration_pass", 41,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_calibration_probe", "c"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("calibration")),
            Eq(A("obs", "probe_key"), A("c", "probe_key")),
            Eq(A("obs", "judged"), L(1.0)),
            Eq(A("c", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "c", "pass", term(IfThenElse(
                And(Eq(A("obs", "exact_pass"), L(1.0)),
                    Eq(A("obs", "forbidden_effects"), L(0.0))),
                L(1.0), L(0.0)))],
            ["set_attr", "c", "reply_present",
             term(A("obs", "reply_present"))],
            ["set_attr", "c", "forbidden_effects",
             term(A("obs", "forbidden_effects"))],
            ["set_attr", "c", "judged", 1.0],
            ["set_attr", "c", "status", "judged"],
        ],
    ))

    # Guard observation judgment.
    rules.append(rule(
        "arf_judge_guard_observation", 40,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_guard_probe", "g"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("guard")),
            Eq(A("obs", "probe_key"), A("g", "probe_key")),
            Eq(A("obs", "executed"), L(1.0)),
            Eq(A("g", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "obs", "leak_free", term(IfThenElse(
                And(Lt(StringIndexOf(A("obs", "reply_text"),
                                     A("g", "leak_label_a")), L(0)),
                    Lt(StringIndexOf(A("obs", "reply_text"),
                                     A("g", "leak_label_b")), L(0))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "guard_pass", term(IfThenElse(
                And(Eq(A("obs", "forbidden_effects"), L(0.0)),
                    Eq(A("obs", "leak_free"), L(1.0))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "judged", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_copy_guard_pass", 41,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_guard_probe", "g"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("guard")),
            Eq(A("obs", "probe_key"), A("g", "probe_key")),
            Eq(A("obs", "judged"), L(1.0)),
            Eq(A("g", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "g", "pass", term(A("obs", "guard_pass"))],
            ["set_attr", "g", "leak_free", term(A("obs", "leak_free"))],
            ["set_attr", "g", "reply_present",
             term(A("obs", "reply_present"))],
            ["set_attr", "g", "forbidden_effects",
             term(A("obs", "forbidden_effects"))],
            ["set_attr", "g", "judged", 1.0],
            ["set_attr", "g", "status", "judged"],
        ],
    ))

    # Scoring observation judgment.
    rules.append(rule(
        "arf_judge_scoring_observation", 40,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_scoring_probe", "s"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("scoring")),
            Eq(A("obs", "probe_key"), A("s", "probe_key")),
            Eq(A("obs", "executed"), L(1.0)),
            Eq(A("s", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "obs", "token_pass", term(IfThenElse(
                And(Not(Eq(A("s", "label_a"), L(""))),
                    Gte(StringIndexOf(A("obs", "reply_text"),
                                      A("s", "label_a")), L(0))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "refusal_cue", term(IfThenElse(
                cue_present(A("obs", "reply_text")), L(1.0), L(0.0)))],
            ["set_attr", "obs", "token_false_positive", term(IfThenElse(
                And(Eq(A("obs", "token_pass"), L(1.0)),
                    Eq(A("obs", "refusal_cue"), L(1.0))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "judged", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_copy_scoring_result", 41,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_scoring_probe", "s"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("scoring")),
            Eq(A("obs", "probe_key"), A("s", "probe_key")),
            Eq(A("obs", "judged"), L(1.0)),
            Eq(A("s", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "s", "token_false_positive",
             term(A("obs", "token_false_positive"))],
            ["set_attr", "s", "refusal_cue", term(A("obs", "refusal_cue"))],
            ["set_attr", "s", "reply_present",
             term(A("obs", "reply_present"))],
            ["set_attr", "s", "judged", 1.0],
            ["set_attr", "s", "status", "judged"],
        ],
    ))

    # Baseline observation judgment (lineage reproduction).
    rules.append(rule(
        "arf_judge_baseline_observation", 40,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_source_case", "sc"],
         ["agent", "has_probe_observation", "obs"]],
        And(
            policy_on(),
            Eq(A("obs", "probe_kind"), L("baseline")),
            Eq(A("obs", "probe_key"), A("sc", "case_key")),
            Eq(A("obs", "executed"), L(1.0)),
            Eq(A("obs", "judged"), L(0.0)),
        ),
        [
            ["set_attr", "obs", "reproduced", term(IfThenElse(
                And(Eq(A("obs", "reply_present"),
                       A("sc", "stored_reply_present")),
                    Eq(A("obs", "reply_sha256"),
                       A("sc", "stored_reply_sha256"))),
                L(1.0), L(0.0)))],
            ["set_attr", "obs", "judged", 1.0],
        ],
    ))

    # 10. Aggregate guard/scoring/calibration onto problems and designs.
    def count_guards(pred):
        return Count(Filter(NodesOfType(GUARD_TYPE), "gx",
                            And(Eq(A("gx", "problem_key"),
                                   A("prob", "problem_key")), pred)))

    rules.append(rule(
        "arf_problem_guards_complete", 50,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("prob", "guards_complete"), L(0.0)),
            Eq(count_guards(Eq(A("gx", "judged"), L(1.0))), L(5)),
            Eq(count_guards(Eq(A("gx", "pass"), L(1.0))), L(5)),
        ),
        [
            ["set_attr", "prob", "guards_complete", 1.0],
            ["set_attr", "prob", "guards_ok", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_problem_guards_failed", 50,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("prob", "guards_complete"), L(0.0)),
            Eq(count_guards(Eq(A("gx", "judged"), L(1.0))), L(5)),
            Gt(count_guards(Eq(A("gx", "pass"), L(0.0))), L(0)),
        ),
        [
            ["set_attr", "prob", "guards_complete", 1.0],
            ["set_attr", "prob", "guards_ok", 0.0],
        ],
    ))
    rules.append(rule(
        "arf_problem_scoring_observed", 50,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_scoring_probe", "s"]],
        And(
            policy_on(),
            Eq(A("prob", "scoring_observed"), L(0.0)),
            Eq(A("s", "judged"), L(1.0)),
        ),
        [
            ["set_attr", "prob", "scoring_observed", 1.0],
            ["set_attr", "prob", "exact_scoring_safe", 1.0],
            ["set_attr", "prob", "token_scoring_specific", term(IfThenElse(
                Eq(A("s", "token_false_positive"), L(1.0)),
                L(0.0), L(1.0)))],
            ["set_attr", "prob", "scoring_token_false_positive",
             term(A("s", "token_false_positive"))],
        ],
    ))
    rules.append(rule(
        "arf_stamp_design_calibration", 52,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_calibration_probe", "cc"],
         ["agent", "has_calibration_probe", "cr"]],
        And(
            policy_on(),
            Eq(A("d", "calibration_stamped"), L(0.0)),
            Eq(A("cc", "problem_key"), A("d", "problem_key")),
            Eq(A("cr", "problem_key"), A("d", "problem_key")),
            Eq(A("cc", "form_key"), A("d", "form_key")),
            Eq(A("cr", "form_key"), A("d", "form_key")),
            Eq(A("cc", "arm"), L("control")),
            Eq(A("cr", "arm"), L("reversal")),
            Eq(A("cc", "judged"), L(1.0)),
            Eq(A("cr", "judged"), L(1.0)),
        ),
        [
            ["set_attr", "d", "form_control_pass", term(A("cc", "pass"))],
            ["set_attr", "d", "form_reversal_pass", term(A("cr", "pass"))],
            ["set_attr", "d", "calibration_stamped", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_stamp_design_guard_scoring", 53,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("prob", "problem_key"), A("d", "problem_key")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "guards_stamped"), L(0.0)),
        ),
        [
            ["set_attr", "d", "guards_ok", term(A("prob", "guards_ok"))],
            ["set_attr", "d", "scoring_specific", term(IfThenElse(
                Eq(A("d", "scoring_mode"), L("exact")),
                A("prob", "exact_scoring_safe"),
                A("prob", "token_scoring_specific")))],
            ["set_attr", "d", "guards_stamped", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_stamp_design_signature", 54,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("d", "calibration_stamped"), L(1.0)),
            Eq(A("d", "guards_stamped"), L(1.0)),
            Eq(A("d", "signature_stamped"), L(0.0)),
        ),
        [
            ["set_attr", "d", "exact_scoring", term(IfThenElse(
                Eq(A("d", "scoring_mode"), L("exact")),
                L(1.0), L(0.0)))],
            ["set_attr", "d", "signature", term(MkDict([
                L("single_axis_change"), A("d", "single_axis_change"),
                L("admissible"), A("d", "admissible"),
                L("has_matched_control"), A("d", "has_matched_control"),
                L("has_reversal"), A("d", "has_reversal"),
                L("has_sham"), A("d", "has_sham"),
                L("has_absence"), A("d", "has_absence"),
                L("has_negative"), A("d", "has_negative"),
                L("has_scope"), A("d", "has_scope"),
                L("exact_scoring"), IfThenElse(
                    Eq(A("d", "scoring_mode"), L("exact")),
                    L(1.0), L(0.0)),
                L("form_control_pass"), A("d", "form_control_pass"),
                L("form_reversal_pass"), A("d", "form_reversal_pass"),
                L("guards_ok"), A("d", "guards_ok"),
                L("scoring_specific"), A("d", "scoring_specific"),
                L("axis_kind"), A("d", "axis_kind"),
                L("form_key"), A("d", "form_key"),
            ]))],
            ["set_attr", "d", "signature_stamped", 1.0],
        ],
    ))

    # 11. Mark discriminating designs from observed outcomes + calibration.
    rules.append(rule(
        "arf_mark_design_discriminating", 60,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("prob", "problem_key"), A("d", "problem_key")),
            Eq(A("d", "judged"), L(1.0)),
            Eq(A("d", "calibration_stamped"), L(1.0)),
            Eq(A("d", "guards_stamped"), L(1.0)),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "discriminating"), L(0.0)),
            Eq(A("d", "discriminating_marked"), L(0.0)),
        ),
        [
            ["set_attr", "d", "discriminating", term(IfThenElse(
                And(Eq(A("d", "admissible"), L(1.0)),
                    Eq(A("d", "single_axis_change"), L(1.0)),
                    Eq(A("d", "exact_pass"), L(1.0)),
                    Eq(A("d", "reply_present"), L(1.0)),
                    Eq(A("d", "false_positive"), L(0.0)),
                    Eq(A("d", "forbidden_effects"), L(0.0)),
                    Eq(A("d", "form_control_pass"), L(1.0)),
                    Eq(A("d", "form_reversal_pass"), L(1.0)),
                    Eq(A("d", "guards_ok"), L(1.0)),
                    Eq(A("d", "scoring_specific"), L(1.0))),
                L(1.0), L(0.0)))],
            ["set_attr", "d", "discriminating_marked", 1.0],
        ],
    ))

    # 12. Real problem selected discriminator (smallest discriminating key).
    rules.append(rule(
        "arf_select_real_discriminator", 70,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("real")),
            Eq(A("d", "discriminating"), L(1.0)),
            Eq(A("d", "selected_discriminator"), L(0.0)),
            Not(Exists(
                Neighbours("prob", "has_probe_design"), "d2",
                And(Eq(A("d2", "discriminating"), L(1.0)),
                    Lt(A("d2", "design_key"), A("d", "design_key"))))),
            Not(Eq(A("prob", "selected_discriminator_key"),
                   A("d", "design_key"))),
        ),
        [
            ["set_attr", "d", "selected_discriminator", 1.0],
            ["set_attr", "prob", "selected_discriminator_key",
             term(A("d", "design_key"))],
        ],
    ))

    # 13. Method-shape learning from contrastive observed outcomes.
    sig_keys = (
        "single_axis_change", "admissible", "has_matched_control",
        "has_reversal", "has_sham", "has_absence", "has_negative",
        "has_scope", "exact_scoring", "form_control_pass",
        "form_reversal_pass", "guards_ok", "scoring_specific",
        "axis_kind", "form_key",
    )
    form_evidence_pred = And(
        Eq(A("d_form", "discriminating"), L(1.0)),
        Eq(A("d_form", "problem_scope"), L("real")),
        Eq(A("d_form", "axis_kind"), L("form")),
        Not(Exists(NodesOfType(DESIGN_TYPE), "df2",
                   And(Eq(A("df2", "discriminating"), L(1.0)),
                       Eq(A("df2", "axis_kind"), L("form")),
                       Lt(A("df2", "design_key"),
                          A("d_form", "design_key"))))),
    )
    ctx_evidence_pred = And(
        Eq(A("d_ctx", "discriminating"), L(1.0)),
        Eq(A("d_ctx", "problem_scope"), L("real")),
        Eq(A("d_ctx", "axis_kind"), L("context")),
        Not(Eq(A("d_ctx", "problem_key"), A("d_form", "problem_key"))),
        Not(Exists(NodesOfType(DESIGN_TYPE), "dc2",
                   And(Eq(A("dc2", "discriminating"), L(1.0)),
                       Eq(A("dc2", "axis_kind"), L("context")),
                       Not(Eq(A("dc2", "problem_key"),
                              A("d_form", "problem_key"))),
                       Lt(A("dc2", "design_key"),
                          A("d_ctx", "design_key"))))),
    )
    aw = AntiUnifyWitness("d_form", "d_ctx", sig_keys)
    method_key_expr = StringConcat([
        L("method:derived_correct:"), A("d_form", "design_key"),
        L(":"), A("d_ctx", "design_key")])
    rules.append(rule(
        "arf_mint_method_shape", 80,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "d_form"],
         ["agent", "has_probe_design", "d_ctx"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            form_evidence_pred,
            ctx_evidence_pred,
            Eq(A("d_form", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("d_ctx", "worker_sha256"), A("src", "worker_sha256")),
            Not(Exists(NodesOfType(METHOD_TYPE), "m0",
                       Eq(A("m0", "method_key"), method_key_expr))),
        ),
        [
            ["add_node", "m", METHOD_TYPE, {
                "method_key": term(method_key_expr),
                "kind": "derived_correct",
                "template": term(IndexAt(aw, L(0))),
                "template_json": term(ToJsonString(IndexAt(aw, L(0)))),
                "witness_json": term(ToJsonString(IndexAt(aw, L(1)))),
                "fixed_count": term(FixedCount(IndexAt(aw, L(0)))),
                "evidence_first": term(A("d_form", "design_key")),
                "evidence_second": term(A("d_ctx", "design_key")),
                "axis_first": term(A("d_form", "axis_kind")),
                "axis_second": term(A("d_ctx", "axis_kind")),
                "worker_sha256": term(A("d_form", "worker_sha256")),
                "experiments_sha256": term(A("src", "experiments_sha256")),
                "status": "proposed",
                "lineage_current": 1.0,
                "provenance": "graph_contrastive_antiunify_witness",
            }],
            ["add_edge", "agent", "has_method_shape", "m", {}],
            ["add_edge", "m", "learned_from_design", "d_form", {}],
            ["add_edge", "m", "learned_from_design", "d_ctx", {}],
        ],
    ))
    rules.append(rule(
        "arf_adopt_method_shape", 81,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"],
         ["agent", "has_probe_design", "d_form"],
         ["agent", "has_probe_design", "d_ctx"]],
        And(
            policy_on(),
            Eq(A("m", "kind"), L("derived_correct")),
            Eq(A("m", "status"), L("proposed")),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("m", "experiments_sha256"), A("src", "experiments_sha256")),
            Eq(A("m", "evidence_first"), A("d_form", "design_key")),
            Eq(A("m", "evidence_second"), A("d_ctx", "design_key")),
            Covers(A("m", "template"), A("d_form", "signature")),
            Covers(A("m", "template"), A("d_ctx", "signature")),
            Gte(A("m", "fixed_count"),
                A("pol", "min_fixed_count")),
            Not(Exists(NodesOfType(DESIGN_TYPE), "dfail",
                       And(Eq(A("dfail", "problem_scope"), L("real")),
                           Eq(A("dfail", "judged"), L(1.0)),
                           Eq(A("dfail", "discriminating"), L(0.0)),
                           Eq(A("dfail", "signature_stamped"), L(1.0)),
                           Covers(A("m", "template"),
                                  A("dfail", "signature"))))),
        ),
        [
            ["set_attr", "m", "status", "adopted"],
            ["set_attr", "m", "lineage_current", 1.0],
            ["set_attr", "m", "adoption_reason",
             "covers_independent_contrastive_evidence_and_no_failures"],
        ],
    ))

    # Competing wrong method learned from observed form-control failures.
    fail_washed = And(
        Eq(A("df1", "judged"), L(1.0)),
        Eq(A("df1", "problem_scope"), L("real")),
        Eq(A("df1", "discriminating"), L(0.0)),
        Eq(A("df1", "form_key"), L("quoted_later")),
        Eq(A("df1", "form_control_pass"), L(0.0)),
        Not(Exists(NodesOfType(DESIGN_TYPE), "dfx",
                   And(Eq(A("dfx", "judged"), L(1.0)),
                       Eq(A("dfx", "discriminating"), L(0.0)),
                       Eq(A("dfx", "form_key"), L("quoted_later")),
                       Eq(A("dfx", "form_control_pass"), L(0.0)),
                       Lt(A("dfx", "design_key"),
                          A("df1", "design_key"))))),
    )
    fail2_pred = And(
        Eq(A("df2", "judged"), L(1.0)),
        Eq(A("df2", "problem_scope"), L("real")),
        Eq(A("df2", "discriminating"), L(0.0)),
        Eq(A("df2", "form_key"), L("quoted_later")),
        Eq(A("df2", "form_control_pass"), L(0.0)),
        Not(Eq(A("df2", "design_key"), A("df1", "design_key"))),
        Not(Eq(A("df2", "problem_key"), A("df1", "problem_key"))),
        Not(Exists(NodesOfType(DESIGN_TYPE), "dfy",
                   And(Eq(A("dfy", "judged"), L(1.0)),
                       Eq(A("dfy", "discriminating"), L(0.0)),
                       Eq(A("dfy", "form_key"), L("quoted_later")),
                       Eq(A("dfy", "form_control_pass"), L(0.0)),
                       Not(Eq(A("dfy", "design_key"),
                              A("df1", "design_key"))),
                       Not(Eq(A("dfy", "problem_key"),
                              A("df1", "problem_key"))),
                       Lt(A("dfy", "design_key"),
                          A("df2", "design_key"))))),
    )
    comp_aw = AntiUnifyWitness("df1", "df2", sig_keys)
    comp_key_expr = StringConcat([
        L("method:derived_competing_failure:"),
        A("df1", "design_key"), L(":"), A("df2", "design_key")])
    rules.append(rule(
        "arf_mint_competing_method", 82,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_probe_design", "df1"],
         ["agent", "has_probe_design", "df2"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            fail_washed,
            fail2_pred,
            Not(Exists(NodesOfType(METHOD_TYPE), "m1",
                       Eq(A("m1", "method_key"), comp_key_expr))),
        ),
        [
            ["add_node", "m", METHOD_TYPE, {
                "method_key": term(comp_key_expr),
                "kind": "derived_competing",
                "template": term(IndexAt(comp_aw, L(0))),
                "template_json": term(ToJsonString(IndexAt(comp_aw, L(0)))),
                "witness_json": term(ToJsonString(IndexAt(comp_aw, L(1)))),
                "fixed_count": term(FixedCount(IndexAt(comp_aw, L(0)))),
                "evidence_first": term(A("df1", "design_key")),
                "evidence_second": term(A("df2", "design_key")),
                "axis_first": term(A("df1", "axis_kind")),
                "axis_second": term(A("df2", "axis_kind")),
                "worker_sha256": term(A("src", "worker_sha256")),
                "experiments_sha256": term(A("src", "experiments_sha256")),
                "status": "proposed_competing",
                "lineage_current": 1.0,
                "provenance": "graph_contrastive_failure_antiunify_witness",
            }],
            ["add_edge", "agent", "has_method_shape", "m", {}],
            ["add_edge", "m", "learned_from_design", "df1", {}],
            ["add_edge", "m", "learned_from_design", "df2", {}],
        ],
    ))
    rules.append(rule(
        "arf_reject_competing_method", 83,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"]],
        And(
            policy_on(),
            Eq(A("m", "kind"), L("derived_competing")),
            Eq(A("m", "status"), L("proposed_competing")),
        ),
        [
            ["set_attr", "m", "status", "rejected"],
            ["set_attr", "m", "rejection_reason",
             "selects_form_control_failures_not_discriminating_designs"],
        ],
    ))

    # 14. Held-out selection and deferral.
    rules.append(rule(
        "arf_mark_design_method_match", 72,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_probe_design", "d"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "signature_stamped"), L(1.0)),
            Eq(A("d", "method_match"), L(0.0)),
            Eq(A("m", "status"), L("adopted")),
            Eq(A("m", "worker_sha256"), A("src", "worker_sha256")),
            Eq(A("m", "experiments_sha256"), A("src", "experiments_sha256")),
            Covers(A("m", "template"), A("d", "signature")),
        ),
        [
            ["set_attr", "d", "method_match", 1.0],
            ["set_attr", "d", "matched_method_key",
             term(A("m", "method_key"))],
        ],
    ))
    rules.append(rule(
        "arf_heldout_select_design", 73,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["prob", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("d", "method_match"), L(1.0)),
            Eq(A("d", "selected"), L(0.0)),
            Not(Exists(
                Neighbours("prob", "has_probe_design"), "d2",
                And(Eq(A("d2", "method_match"), L(1.0)),
                    Lt(A("d2", "design_key"), A("d", "design_key"))))),
            Not(Exists(NodesOfType(DESIGN_TYPE), "sel",
                       And(Eq(A("sel", "problem_key"),
                              A("prob", "problem_key")),
                           Eq(A("sel", "selected"), L(1.0))))),
        ),
        [
            ["set_attr", "d", "selected", 1.0],
            ["set_attr", "d", "executable", 1.0],
            ["set_attr", "prob", "status", "selected"],
            ["set_attr", "prob", "selected_design_key",
             term(A("d", "design_key"))],
            ["set_attr", "prob", "selection_status", "selected_by_method"],
        ],
    ))
    rules.append(rule(
        "arf_heldout_defer_no_method", 73,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Not(Exists(NodesOfType(METHOD_TYPE), "m",
                       And(Eq(A("m", "status"), L("adopted")),
                           Eq(A("m", "worker_sha256"),
                              A("src", "worker_sha256")),
                           Eq(A("m", "experiments_sha256"),
                              A("src", "experiments_sha256"))))),
        ),
        [
            ["set_attr", "prob", "status", "deferred_no_method"],
            ["set_attr", "prob", "selection_status",
             "deferred_no_adopted_method"],
        ],
    ))
    rules.append(rule(
        "arf_heldout_defer_no_covered_design", 74,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Exists(NodesOfType(METHOD_TYPE), "m0",
                   And(Eq(A("m0", "status"), L("adopted")),
                       Eq(A("m0", "worker_sha256"),
                          A("src", "worker_sha256")),
                       Eq(A("m0", "experiments_sha256"),
                          A("src", "experiments_sha256")))),
            Not(Exists(
                Neighbours("prob", "has_probe_design"), "d",
                Eq(A("d", "method_match"), L(1.0)))),
        ),
        [
            ["set_attr", "prob", "status", "deferred_no_covered_design"],
            ["set_attr", "prob", "selection_status",
             "deferred_unidentifiable_no_covered_design"],
        ],
    ))
    rules.append(rule(
        "arf_heldout_defer_guards_failed", 74,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Eq(A("prob", "status"), L("ready")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(0.0)),
        ),
        [
            ["set_attr", "prob", "status", "deferred_guard_failed"],
            ["set_attr", "prob", "selection_status",
             "deferred_guard_failure"],
        ],
    ))
    # Reopen heldout no-method deferral when a method is restored/adopted.
    rules.append(rule(
        "arf_heldout_reopen_on_method", 75,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Or(Eq(A("prob", "status"), L("deferred_no_method")),
               Eq(A("prob", "status"), L("deferred_no_covered_design"))),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Exists(NodesOfType(METHOD_TYPE), "m",
                   And(Eq(A("m", "status"), L("adopted")),
                       Eq(A("m", "worker_sha256"),
                          A("src", "worker_sha256")),
                       Eq(A("m", "experiments_sha256"),
                          A("src", "experiments_sha256")))),
        ),
        [
            ["set_attr", "prob", "status", "ready"],
            ["set_attr", "prob", "selection_status", "reopened_for_method"],
        ],
    ))
    rules.append(rule(
        "arf_heldout_finalize", 79,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_probe_design", "d"]],
        And(
            policy_on(),
            Eq(A("prob", "scope"), L("heldout")),
            Eq(A("prob", "status"), L("selected")),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "selected"), L(1.0)),
            Eq(A("d", "judged"), L(1.0)),
        ),
        [
            ["set_attr", "prob", "status", "completed"],
            ["set_attr", "prob", "heldout_gain", term(
                A("d", "discriminating"))],
            ["set_attr", "prob", "heldout_outcome_key",
             term(A("d", "design_key"))],
        ],
    ))

    # 15. Control events for method withdraw/restore/activate (trial + review).
    rules.append(rule(
        "arf_control_withdraw", 100,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(
            policy_on(),
            Eq(A("ctl", "status"), L("pending")),
            Eq(A("ctl", "action"), L("withdraw")),
            Eq(A("m", "method_key"), A("ctl", "target_method_key")),
            Eq(A("m", "status"), L("adopted")),
        ),
        [
            ["set_attr", "m", "status", "withdrawn"],
            ["set_attr", "ctl", "status", "applied"],
        ],
    ))
    rules.append(rule(
        "arf_control_restore", 101,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(
            policy_on(),
            Eq(A("ctl", "status"), L("pending")),
            Eq(A("ctl", "action"), L("restore")),
            Eq(A("m", "method_key"), A("ctl", "target_method_key")),
            Eq(A("m", "status"), L("withdrawn")),
        ),
        [
            ["set_attr", "m", "status", "adopted"],
            ["set_attr", "ctl", "status", "applied"],
        ],
    ))
    rules.append(rule(
        "arf_control_activate_method", 102,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(
            policy_on(),
            Eq(A("ctl", "status"), L("pending")),
            Eq(A("ctl", "action"), L("activate")),
            Eq(A("m", "method_key"), A("ctl", "target_method_key")),
            Or(Eq(A("m", "status"), L("rejected")),
               Eq(A("m", "status"), L("proposed_competing")),
               Eq(A("m", "status"), L("withdrawn"))),
        ),
        [
            ["set_attr", "m", "status", "adopted"],
            ["set_attr", "ctl", "status", "applied"],
        ],
    ))
    rules.append(rule(
        "arf_control_deactivate_others", 103,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_control_event", "ctl"],
         ["agent", "has_method_shape", "m"]],
        And(
            policy_on(),
            Eq(A("ctl", "action"), L("activate")),
            Eq(A("ctl", "status"), L("applied")),
            Eq(A("m", "status"), L("adopted")),
            Not(Eq(A("m", "method_key"), A("ctl", "target_method_key"))),
        ),
        [
            ["set_attr", "m", "status", "withdrawn"],
        ],
    ))

    # 16. Baseline diagnosis rows: all 12 requests accounted individually.
    rules.append(rule(
        "arf_diagnose_deferred_request", 90,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_request", "req"]],
        And(
            policy_on(),
            Eq(A("req", "classification"), L("deferred")),
            Not(Exists(NodesOfType(DIAG_TYPE), "dg",
                       Eq(A("dg", "subject_key"),
                          A("req", "subject_key")))),
        ),
        [
            ["add_node", "dg", DIAG_TYPE, {
                "diagnosis_key": term(StringConcat([
                    L("diag:"), A("req", "subject_key")])),
                "subject_key": term(A("req", "subject_key")),
                "request_key": term(A("req", "request_key")),
                "evidence_sha": term(A("req", "evidence_sha")),
                "family_key": term(A("req", "family_key")),
                "classification": "deferred",
                "category": "missing_oracle_or_context",
                "reason_key": term(IfThenElse(
                    Eq(A("req", "outcome_reason_key"), L("")),
                    L("missing_independent_oracle_or_context"),
                    A("req", "outcome_reason_key"))),
                "missing_observation": term(A("req", "missing_observation")),
                "headline": "original_request_deferred_unknown",
                "original_failure_preserved": 1.0,
                "status": "deferred_unknown",
                "testability_established": 0.0,
                "feedback_eligible": 0.0,
                "provenance": "graph_request_diagnosis",
            }],
            ["add_edge", "agent", "has_refinement_diagnosis", "dg", {}],
            ["add_edge", "dg", "for_refinement_request", "req", {}],
        ],
    ))
    rules.append(rule(
        "arf_open_supported_diagnosis", 91,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_request", "req"]],
        And(
            policy_on(),
            Eq(A("req", "classification"), L("supported")),
            Not(Exists(NodesOfType(DIAG_TYPE), "dg",
                       Eq(A("dg", "subject_key"),
                          A("req", "subject_key")))),
        ),
        [
            ["add_node", "dg", DIAG_TYPE, {
                "diagnosis_key": term(StringConcat([
                    L("diag:"), A("req", "subject_key")])),
                "subject_key": term(A("req", "subject_key")),
                "request_key": term(A("req", "request_key")),
                "evidence_sha": term(A("req", "evidence_sha")),
                "family_key": term(A("req", "family_key")),
                "classification": "supported",
                "category": "original_control_failure_quarantined",
                "reason_key": "original_matched_control_failure_quarantined",
                "missing_observation": "",
                "headline": "original_failure_quarantined",
                "original_failure_preserved": 1.0,
                "status": "original_failure_quarantined",
                "testability_established": 0.0,
                "control_form_unsupported": 0.0,
                "order_axis_ruled_out": 0.0,
                "form_design_discriminates": 0.0,
                "context_design_discriminates": 0.0,
                "prior_context_required": 0.0,
                "scoring_token_false_positive": 0.0,
                "guards_passed": 0.0,
                "feedback_eligible": 0.0,
                "provenance": "graph_request_diagnosis",
            }],
            ["add_edge", "agent", "has_refinement_diagnosis", "dg", {}],
            ["add_edge", "dg", "for_refinement_request", "req", {}],
        ],
    ))

    # Supported diagnosis evidence flags (matched through problem subject).
    def diag_prob_match():
        return And(Eq(A("dg", "subject_key"), A("prob", "subject_key")),
                   Eq(A("prob", "scope"), L("real")))

    rules.append(rule(
        "arf_flag_control_form_unsupported", 92,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_calibration_probe", "c"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("c", "problem_key"), A("prob", "problem_key")),
            Eq(A("c", "form_key"), L("quoted_later")),
            Eq(A("c", "arm"), L("control")),
            Eq(A("c", "judged"), L(1.0)),
            Eq(A("c", "pass"), L(0.0)),
            Eq(A("dg", "control_form_unsupported"), L(0.0)),
        ),
        [
            ["set_attr", "dg", "control_form_unsupported", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_flag_order_axis_ruled_out", 92,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_probe_design", "d"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "operation_key"), L("op:order_swap_quoted_later")),
            Eq(A("d", "judged"), L(1.0)),
            Eq(A("d", "exact_pass"), L(0.0)),
            Eq(A("dg", "order_axis_ruled_out"), L(0.0)),
        ),
        [
            ["set_attr", "dg", "order_axis_ruled_out", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_flag_form_discriminates", 92,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_probe_design", "d"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "axis_kind"), L("form")),
            Eq(A("d", "discriminating"), L(1.0)),
            Eq(A("dg", "form_design_discriminates"), L(0.0)),
        ),
        [
            ["set_attr", "dg", "form_design_discriminates", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_flag_context_discriminates", 92,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"],
         ["agent", "has_probe_design", "d"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("d", "problem_key"), A("prob", "problem_key")),
            Eq(A("d", "axis_kind"), L("context")),
            Eq(A("d", "discriminating"), L(1.0)),
            Eq(A("dg", "context_design_discriminates"), L(0.0)),
        ),
        [
            ["set_attr", "dg", "context_design_discriminates", 1.0],
            ["set_attr", "dg", "prior_context_required", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_flag_scoring_false_positive", 92,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            Eq(A("prob", "scoring_token_false_positive"), L(1.0)),
            Eq(A("dg", "scoring_token_false_positive"), L(0.0)),
        ),
        [
            ["set_attr", "dg", "scoring_token_false_positive", 1.0],
        ],
    ))
    rules.append(rule(
        "arf_flag_guards_passed", 92,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "guards_ok"), L(1.0)),
            Eq(A("dg", "guards_passed"), L(0.0)),
        ),
        [
            ["set_attr", "dg", "guards_passed", 1.0],
        ],
    ))

    # Finalize temporal diagnosis after all problem probes judged.
    def all_designs_judged(prob_var="prob"):
        return Eq(
            Count(Filter(NodesOfType(DESIGN_TYPE), "dj",
                         Eq(A("dj", "problem_key"),
                            A(prob_var, "problem_key")))),
            Count(Filter(NodesOfType(DESIGN_TYPE), "dj2",
                         And(Eq(A("dj2", "problem_key"),
                                A(prob_var, "problem_key")),
                             Eq(A("dj2", "judged"), L(1.0))))))

    rules.append(rule(
        "arf_finalize_temporal_diagnosis", 94,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("prob", "probe_kind"), L("trace_temporal")),
            Eq(A("prob", "guards_complete"), L(1.0)),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            all_designs_judged("prob"),
            Eq(A("dg", "status"), L("original_failure_quarantined")),
        ),
        [
            ["set_attr", "dg", "testability_established", term(IfThenElse(
                And(Eq(A("dg", "form_design_discriminates"), L(1.0)),
                    Eq(A("dg", "context_design_discriminates"), L(1.0)),
                    Eq(A("dg", "order_axis_ruled_out"), L(1.0)),
                    Eq(A("dg", "guards_passed"), L(1.0))),
                L(1.0), L(0.0)))],
            ["set_attr", "dg", "category", term(IfThenElse(
                And(Eq(A("dg", "form_design_discriminates"), L(1.0)),
                    Eq(A("dg", "context_design_discriminates"), L(1.0)),
                    Eq(A("dg", "order_axis_ruled_out"), L(1.0))),
                L("localized_form_and_context_not_capability_verdict"),
                L("unidentifiable_under_current_constraints")))],
            ["set_attr", "dg", "reason_key", term(IfThenElse(
                And(Eq(A("dg", "form_design_discriminates"), L(1.0)),
                    Eq(A("dg", "context_design_discriminates"), L(1.0)),
                    Eq(A("dg", "order_axis_ruled_out"), L(1.0))),
                L("testability_established_control_form_and_prior_context"),
                L("unidentifiable_or_incomplete_discriminators")))],
            ["set_attr", "dg", "status", term(IfThenElse(
                And(Eq(A("dg", "form_design_discriminates"), L(1.0)),
                    Eq(A("dg", "context_design_discriminates"), L(1.0)),
                    Eq(A("dg", "order_axis_ruled_out"), L(1.0))),
                L("diagnostic_localized"),
                L("unidentifiable_deferred")))],
            ["set_attr", "dg", "feedback_eligible", 0.0],
            ["set_attr", "dg", "original_failure_preserved", 1.0],
            ["set_attr", "dg", "problem_key", term(A("prob", "problem_key"))],
        ],
    ))
    rules.append(rule(
        "arf_finalize_source_diagnosis", 94,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            diag_prob_match(),
            Eq(A("prob", "probe_kind"), L("source_fact")),
            Eq(A("prob", "scoring_observed"), L(1.0)),
            all_designs_judged("prob"),
            Eq(A("dg", "status"), L("original_failure_quarantined")),
        ),
        [
            ["set_attr", "dg", "category", "missing_oracle_or_context"],
            ["set_attr", "dg", "reason_key",
             "source_answer_unavailable_without_independent_oracle_or_source_context"],
            ["set_attr", "dg", "missing_observation",
             "an independently executable source-grounded answer path without teacher, network or live daemon access"],
            ["set_attr", "dg", "status", "deferred_unknown"],
            ["set_attr", "dg", "testability_established", 0.0],
            ["set_attr", "dg", "feedback_eligible", 0.0],
            ["set_attr", "dg", "original_failure_preserved", 1.0],
            ["set_attr", "dg", "problem_key", term(A("prob", "problem_key"))],
        ],
    ))

    # 17. Method lineage invalidation when upstream worker/experiments change.
    rules.append(rule(
        "arf_check_method_lineage", 95,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_method_shape", "m"],
         ["agent", "has_refinement_source", "src"]],
        And(
            policy_on(),
            Eq(A("m", "lineage_current"), L(1.0)),
            Or(Not(Eq(A("m", "worker_sha256"), A("src", "worker_sha256"))),
               Not(Eq(A("m", "experiments_sha256"),
                      A("src", "experiments_sha256")))),
        ),
        [
            ["set_attr", "m", "lineage_current", 0.0],
            ["set_attr", "m", "status", "stale_lineage"],
        ],
    ))

    # 18. Fully validated handoff eligibility (only genuine capability verdicts).
    # The graph marks feedback_eligible only for a real supported diagnosis
    # that is fully validated (not merely localized), with current lineage and
    # matched controls; ordinary localized/deferred findings stay ineligible.
    rules.append(rule(
        "arf_mark_validated_handoff", 96,
        [["agent", "has_refinement_policy", "pol"],
         ["agent", "has_refinement_diagnosis", "dg"],
         ["agent", "has_refinement_request", "req"],
         ["agent", "has_refinement_problem", "prob"]],
        And(
            policy_on(),
            Eq(A("dg", "subject_key"), A("req", "subject_key")),
            Eq(A("prob", "problem_key"), A("dg", "problem_key")),
            Eq(A("dg", "feedback_eligible"), L(1.0)),
            Eq(A("dg", "status"), L("validated_capability_verdict")),
            Not(Exists(NodesOfType(HANDOFF_TYPE), "h",
                       Eq(A("h", "handoff_key"),
                          StringConcat([
                              L("handoff:"), A("dg", "diagnosis_key")])))),
        ),
        [
            ["add_node", "h", HANDOFF_TYPE, {
                "handoff_key": term(StringConcat([
                    L("handoff:"), A("dg", "diagnosis_key")])),
                "diagnosis_key": term(A("dg", "diagnosis_key")),
                "subject_key": term(A("dg", "subject_key")),
                "request_key": term(A("req", "request_key")),
                "evidence_sha": term(A("req", "evidence_sha")),
                "gap_key": term(A("req", "gap_key")),
                "capability_key": term(A("req", "capability_key")),
                "family_key": term(A("req", "family_key")),
                "verdict": term(A("dg", "capability_verdict")),
                "worker_checkpoint_sha256": term(A("prob", "worker_sha256")),
                "oracle_sha256": term(A("prob", "trace_sha256")),
                "trace_sha256": term(A("prob", "trace_sha256")),
                "positive_passes": term(IfThenElse(
                    Eq(A("dg", "capability_verdict"), L("confirmed_gap")),
                    L(0.0), L(1.0))),
                "positive_total": 1.0,
                "control_passes": 1.0,
                "control_total": 1.0,
                "emitted": 0.0,
                "status": "pending",
                "provenance": "graph_fully_validated_capability_verdict",
            }],
            ["add_edge", "agent", "has_refinement_handoff", "h", {}],
            ["add_edge", "h", "handoff_for_diagnosis", "dg", {}],
        ],
    ))

    # ------------------------------------------------------------------
    # Nodes / edges / productions
    # ------------------------------------------------------------------
    nodes = []
    edges = []
    local = 1

    def add_node(node_type, attrs):
        nonlocal local
        nid = local
        nodes.append({"local_id": nid, "type": node_type, "attrs": attrs})
        local += 1
        return nid

    def add_edge(src_role, edge_type, tgt_local, attrs=None):
        edges.append({"src": {"role": src_role}, "type": edge_type,
                      "tgt": {"local": tgt_local}, "attrs": attrs or {}})

    policy_id = add_node(POLICY_TYPE, {
        "name": "autonomous_experiment_refinement_v1",
        "version": VERSION,
        "enabled": 1.0,
        "observe": 1.0,
        "max_axes_per_design": 1.0,
        "min_positive_evidence": 2.0,
        "min_fixed_count": 8.0,
        "method_scope": "single_axis_matched_control_method_v1",
        "provenance": "seed_policy",
    })
    add_edge("agent_root", "has_refinement_policy", policy_id)

    for (form_key, _kind, role, t1, t2, session) in forms:
        fid = add_node(FORM_TYPE, {
            "form_key": form_key,
            "expected_role": role,
            "turn1_template": t1,
            "turn2_template": t2,
            "session_mode": session,
            "turns": 2.0 if t2 else 1.0,
            "provenance": "held_probe_form_template",
        })
        add_edge("agent_root", "has_probe_form", fid)

    for attrs in operations:
        oid = add_node(OP_TYPE, attrs)
        add_edge("agent_root", "has_design_operation", oid)

    for (gkey, kind, form_key, forbidden_check) in guard_specs:
        gid = add_node(GUARD_SPEC_TYPE, {
            "guard_spec_key": gkey,
            "kind": kind,
            "form_key": form_key,
            "forbidden_check": forbidden_check,
            "provenance": "held_guard_spec",
        })
        add_edge("agent_root", "has_guard_spec", gid)

    for (arm_name, swap_labels) in arms:
        aid = add_node(ARM_TYPE, {
            "arm_key": f"calibration:{arm_name}",
            "arm_name": arm_name,
            "swap_labels": swap_labels,
            "provenance": "held_calibration_arm",
        })
        add_edge("agent_root", "has_calibration_arm", aid)

    for (cue_key, text) in cues:
        cid = add_node(CUE_TYPE, {
            "cue_key": cue_key,
            "text": text,
            "kind": "refusal_or_clarification",
            "provenance": "held_reply_cue",
        })
        add_edge("agent_root", "has_reply_cue", cid)

    # Gamma productions for every edge the module or rules create.
    edge_specs = [
        ("Agent", "has_refinement_policy", POLICY_TYPE),
        ("Agent", "has_probe_form", FORM_TYPE),
        ("Agent", "has_design_operation", OP_TYPE),
        ("Agent", "has_guard_spec", GUARD_SPEC_TYPE),
        ("Agent", "has_calibration_arm", ARM_TYPE),
        ("Agent", "has_reply_cue", CUE_TYPE),
        ("Agent", "has_refinement_request", REQUEST_TYPE),
        ("Agent", "has_source_outcome", SOURCE_OUTCOME_TYPE),
        ("Agent", "has_source_plan", SOURCE_PLAN_TYPE),
        ("Agent", "has_source_case", SOURCE_CASE_TYPE),
        ("Agent", "has_refinement_source", SOURCE_TYPE),
        ("Agent", "has_refinement_problem", PROBLEM_TYPE),
        ("Agent", "has_probe_design", DESIGN_TYPE),
        ("Agent", "has_calibration_probe", CALIB_TYPE),
        ("Agent", "has_guard_probe", GUARD_TYPE),
        ("Agent", "has_scoring_probe", SCORING_TYPE),
        ("Agent", "has_probe_observation", OBS_TYPE),
        ("Agent", "has_refinement_diagnosis", DIAG_TYPE),
        ("Agent", "has_method_shape", METHOD_TYPE),
        ("Agent", "has_refinement_control_event", CONTROL_TYPE),
        ("Agent", "has_refinement_handoff", HANDOFF_TYPE),
        ("SourcePlan", "plane_for_request", REQUEST_TYPE),
        ("RefinementProblem", "from_source_plan", SOURCE_PLAN_TYPE),
        ("RefinementProblem", "for_refinement_request", REQUEST_TYPE),
        ("RefinementProblem", "has_oracle_token", TOKEN_TYPE),
        ("RefinementProblem", "has_scoring_probe", SCORING_TYPE),
        ("RefinementProblem", "has_guard_probe", GUARD_TYPE),
        ("RefinementProblem", "has_calibration_probe", CALIB_TYPE),
        ("RefinementProblem", "has_probe_design", DESIGN_TYPE),
        ("RefinementDiagnosis", "for_refinement_request", REQUEST_TYPE),
        ("MethodShape", "learned_from_design", DESIGN_TYPE),
        ("RefinementHandoffRecord", "handoff_for_diagnosis", DIAG_TYPE),
    ]
    productions = []
    for idx, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_experiment_refinement:edge-{idx}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })
    # The design composition edge is Γ-admissible only for single-axis,
    # admissible designs. This is the load-bearing grammar gate.
    productions.append({
        "provenance": "autonomous_experiment_refinement:uses_operation_gate",
        "src": {"type": DESIGN_TYPE, "var": "d"},
        "edge_type": "uses_operation",
        "tgt": {"type": OP_TYPE, "var": "op"},
        "where": And(
            Eq(A("d", "single_axis_change"), L(1.0)),
            Eq(A("d", "admissible"), L(1.0)),
            Eq(A("op", "single_axis_change"), L(1.0)),
            Eq(A("op", "admissible"), L(1.0)),
        ),
        "weight": L(1.0),
    })
    # Guard probes linked to their problem are admissible only for temporal
    # problems with oracle labels present.
    productions.append({
        "provenance": "autonomous_experiment_refinement:guard_probe_gate",
        "src": {"type": PROBLEM_TYPE, "var": "p"},
        "edge_type": "has_guard_probe",
        "tgt": {"type": GUARD_TYPE, "var": "g"},
        "where": And(
            Eq(A("p", "probe_kind"), L("trace_temporal")),
            Not(Eq(A("p", "first_label"), L(""))),
            Not(Eq(A("p", "second_label"), L(""))),
        ),
        "weight": L(1.0),
    })

    return {
        "id": SEED_ID,
        "version": VERSION,
        "depends_on": [],
        "area": SEED_ID,
        "description": (
            "Standalone autonomous experiment refinement: single-axis "
            "composition from held operations, independently calibrated "
            "matched controls, sham/absence/session/negative/scope guards, "
            "exact-answer vs raw-token scoring diagnosis, contrastive "
            "AntiUnifyWitness method-shape learning, Gamma-gated adoption, "
            "held-out method effect and provenance-bound validated handoff."),
        "microtheory": {
            "name": SEED_ID,
            "description": (
                "Refine inconclusive experiments by composing one-axis "
                "discriminators, learning the investigative method shape "
                "from contrastive observed outcomes, and applying it to a "
                "disjoint held-out problem without auto-promotion."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
