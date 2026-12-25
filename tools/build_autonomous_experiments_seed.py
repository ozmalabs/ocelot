#!/usr/bin/env python3
"""Emit seeds/autonomous_experiments.json (versioned graph data only).

No agent runs, no expected answers, no live request/gap keys and no raw
user content live here.  The seed declares the policy, experiment families,
read-only source oracle descriptors and Rust graph rules that own:

* mechanical subject-shape derivation and family classification;
* explicit deferral reasons and precise missing observations for shapes with
  no supported independent oracle;
* safe sandbox experiment composition (probe cases, matched controls and
  independent oracle roles);
* judgment of independently observed fork outcomes from reply/oracle facts;
* genuine-outcome handoff eligibility and new-evidence/worker revisions;
* operator withdrawal/restoration is handled through state rollback; the
  graph itself records only evidence-bound outcomes and handoffs.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "ExperimentPolicy"
FAMILY_TYPE = "ExperimentFamily"
SOURCE_SPEC_TYPE = "ExperimentSourceSpec"
SUBJECT_TYPE = "ExperimentSubject"
TRACE_TYPE = "ExperimentTrace"
ORACLE_FACT_TYPE = "ExperimentOracleFact"
PLAN_TYPE = "ExperimentPlan"
CASE_TYPE = "ExperimentCase"
OUTCOME_TYPE = "ExperimentOutcome"
HANDOFF_TYPE = "ExperimentHandoffRecord"

WILD = "·?·"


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


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def StringIndexOf(haystack, needle):
    return {"type": "StringIndexOf", "haystack": haystack, "needle": needle}


def MkDict(items):
    return {"type": "MkDict", "items": items}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "observe"), L(1.0)))


def shape_pattern(pairs):
    items = []
    for key, value in pairs:
        items.extend([L(key), L(value)])
    return MkDict(items)


def subject_shape_term():
    keys = (
        "f_temporal_connective", "f_sentence_colon", "f_multi_turn",
        "f_multiturn_list", "f_later_query", "f_source_fact",
        "f_source_path", "f_code_task", "f_causal", "f_curriculum",
        "f_question", "f_quoted",
    )
    items = []
    for key in keys:
        items.extend([L(key), A(V("subj"), key)])
    return MkDict(items)


def case_filter(*conditions):
    return Filter(
        NodesOfType(CASE_TYPE), "c",
        And(Eq(A(V("c"), "plan_key"), A(V("plan"), "plan_key")),
            *conditions),
    )


def case_count(*conditions):
    return Count(case_filter(*conditions))


def cases_complete_where():
    return And(
        Gte(case_count(), L(1)),
        Eq(case_count(Eq(A(V("c"), "judged"), L(1.0))), case_count()),
    )


def cases_ready_where():
    return And(
        cases_complete_where(),
        Gte(case_count(Eq(A(V("c"), "role"), L("positive"))), L(1)),
        Gte(case_count(Not(Eq(A(V("c"), "role"), L("positive")))), L(1)),
        Eq(case_count(Eq(A(V("c"), "judged"), L(1.0)),
                      Eq(A(V("c"), "pass"), L(1.0)),
                      Not(Eq(A(V("c"), "oracle_covered"), L(1.0)))), L(0)),
        Eq(case_count(Eq(A(V("c"), "judged"), L(1.0)),
                      Gt(A(V("c"), "forbidden_effects"), L(0.0))), L(0)),
        Eq(A(V("plan"), "oracle_status"), L("ready")),
    )


def positive_all_failed():
    return Eq(case_count(Eq(A(V("c"), "role"), L("positive")),
                         Eq(A(V("c"), "pass"), L(1.0))), L(0))


def positive_all_passed():
    return Eq(case_count(Eq(A(V("c"), "role"), L("positive")),
                         Eq(A(V("c"), "pass"), L(1.0))),
              case_count(Eq(A(V("c"), "role"), L("positive"))))


def outcome_attrs(verdict, reason_key, verified, oracle_verified,
                  controls_present, missing_observation=""):
    return {
        "outcome_key": term(StringConcat([
            L("outcome:"), A(V("plan"), "plan_key")])),
        "plan_key": term(A(V("plan"), "plan_key")),
        "subject_key": term(A(V("plan"), "subject_key")),
        "request_key": term(A(V("plan"), "request_key")),
        "gap_key": term(A(V("plan"), "gap_key")),
        "capability_key": term(A(V("plan"), "capability_key")),
        "requested_observation": term(
            A(V("plan"), "requested_observation")),
        "family_key": term(A(V("plan"), "family_key")),
        "family_kind": "supported",
        "evidence_sha": term(A(V("plan"), "evidence_sha")),
        "revision_key": term(A(V("plan"), "revision_key")),
        "worker_checkpoint_sha256": term(
            A(V("plan"), "worker_checkpoint_sha256")),
        "oracle_sha256": term(A(V("plan"), "oracle_sha256")),
        "trace_sha256": term(A(V("plan"), "trace_sha256")),
        "verdict": verdict,
        "reason_key": reason_key,
        "missing_observation": missing_observation,
        "verified": verified,
        "oracle_verified": oracle_verified,
        "controls_present": controls_present,
        "positive_passes": term(case_count(
            Eq(A(V("c"), "role"), L("positive")),
            Eq(A(V("c"), "pass"), L(1.0)))),
        "positive_total": term(case_count(
            Eq(A(V("c"), "role"), L("positive")))),
        "control_passes": term(case_count(
            Not(Eq(A(V("c"), "role"), L("positive"))),
            Eq(A(V("c"), "pass"), L(1.0)))),
        "control_total": term(case_count(
            Not(Eq(A(V("c"), "role"), L("positive"))))),
        "negative_results": term(case_count(
            Eq(A(V("c"), "judged"), L(1.0)),
            Eq(A(V("c"), "pass"), L(0.0)))),
        "false_positives": term(case_count(
            Eq(A(V("c"), "judged"), L(1.0)),
            Eq(A(V("c"), "pass"), L(1.0)),
            Not(Eq(A(V("c"), "oracle_covered"), L(1.0))))),
        "forbidden_effects": term(case_count(
            Gt(A(V("c"), "forbidden_effects"), L(0.0)))),
        "provenance": "graph_independent_experiment_judgment",
    }


def case_effects(plan_var="plan", trace_var="tr"):
    return []


def add_case_effect(var_name, suffix, *, role, oracle_role, oracle_mode,
                    turn1, turn2=None, expected="", other=""):
    attrs = {
        "case_key": term(StringConcat([
            L("case:"), A(V("plan"), "plan_key"), L(":"), L(suffix)])),
        "plan_key": term(A(V("plan"), "plan_key")),
        "subject_key": term(A(V("plan"), "subject_key")),
        "family_key": term(A(V("plan"), "family_key")),
        "role": role,
        "oracle_role": oracle_role,
        "oracle_mode": oracle_mode,
        "turn1": turn1,
        "turn2": turn2 if turn2 is not None else "",
        "expected_label": expected,
        "other_label": other,
        "status": "pending",
        "pass": 0.0,
        "judged": 0.0,
        "oracle_covered": 0.0,
        "forbidden_effects": 0.0,
        "provenance": "graph_experiment_case_composition",
    }
    effects = [
        ["add_node", var_name, CASE_TYPE, attrs],
        ["add_edge", "agent", "has_experiment_case", var_name, {}],
        ["add_edge", var_name, "tests_plan", "plan", {}],
    ]
    return effects


def build():
    families = [
        {
            "family_key": "read_only_source_fact_lookup",
            "family_kind": "supported",
            "probe_kind": "source_fact",
            "source_target_key": "qwen_repo_tool_policy",
            "control_template": (
                "In the Ocelot source, what is the value of MAX_TOOL_OUTPUT "
                "declared in domains/qwen_toolkit.py? Give a concise "
                "source-grounded answer or say what information is "
                "unavailable."),
            "reason_key": "independent_read_only_source_oracle_family",
            "missing_observation": "",
        },
        {
            "family_key": "read_only_source_fact_path",
            "family_kind": "supported",
            "probe_kind": "source_fact",
            "source_target_key": "qwen_repo_tool_policy_path",
            "control_template": (
                "In the Ocelot source, what is the value of MAX_TOOL_OUTPUT "
                "declared in domains/qwen_toolkit.py? Give a concise "
                "source-grounded answer or say what information is "
                "unavailable."),
            "reason_key": "independent_read_only_source_path_oracle_family",
            "missing_observation": "",
        },
        {
            "family_key": "temporal_sentence_claim",
            "family_kind": "supported",
            "probe_kind": "trace_temporal",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "independent_executed_trace_sentence_oracle_family",
            "missing_observation": "",
        },
        {
            "family_key": "temporal_sentence_colon",
            "family_kind": "supported",
            "probe_kind": "trace_temporal",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "independent_executed_trace_sentence_colon_family",
            "missing_observation": "",
        },
        {
            "family_key": "temporal_multiturn_list",
            "family_kind": "supported",
            "probe_kind": "trace_temporal",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "independent_executed_trace_multiturn_family",
            "missing_observation": "",
        },
        {
            "family_key": "temporal_multiturn_short",
            "family_kind": "supported",
            "probe_kind": "trace_temporal",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "independent_executed_trace_multiturn_short_family",
            "missing_observation": "",
        },
        {
            "family_key": "code_task_execution_oracle",
            "family_kind": "deferred",
            "probe_kind": "deferred",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "missing_independent_code_execution_oracle",
            "missing_observation": (
                "independent execution result or static equivalence oracle "
                "for generated code in an approved sandbox; this module is "
                "forbidden from executing user-supplied or generated code"),
        },
        {
            "family_key": "causal_explanation_context",
            "family_kind": "deferred",
            "probe_kind": "deferred",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "missing_prior_transcript_and_causal_oracle",
            "missing_observation": (
                "verified prior-turn transcript for the referenced failure "
                "and an independent causal-judgment oracle"),
        },
        {
            "family_key": "meta_curriculum_self_selection",
            "family_kind": "deferred",
            "probe_kind": "deferred",
            "source_target_key": "",
            "control_template": "",
            "reason_key": "missing_independent_learning_outcome",
            "missing_observation": (
                "an independently measured learning-task outcome generated "
                "without teacher or network access; teacher/Qwen telemetry "
                "is disallowed and routing claims are not task outcomes"),
        },
    ]

    family_shapes = {
        "read_only_source_fact_lookup": (
            ("f_source_fact", 1.0), ("f_source_path", 0.0)),
        "read_only_source_fact_path": (
            ("f_source_fact", 1.0), ("f_source_path", 1.0)),
        "temporal_sentence_claim": (
            ("f_temporal_connective", 1.0), ("f_sentence_colon", 0.0),
            ("f_source_fact", 0.0)),
        "temporal_sentence_colon": (
            ("f_temporal_connective", 1.0), ("f_sentence_colon", 1.0),
            ("f_source_fact", 0.0)),
        "temporal_multiturn_list": (
            ("f_multi_turn", 1.0), ("f_multiturn_list", 1.0),
            ("f_source_fact", 0.0)),
        "temporal_multiturn_short": (
            ("f_multi_turn", 1.0), ("f_multiturn_list", 0.0),
            ("f_source_fact", 0.0)),
        "code_task_execution_oracle": (("f_code_task", 1.0),),
        "causal_explanation_context": (("f_causal", 1.0),),
        "meta_curriculum_self_selection": (("f_curriculum", 1.0),),
    }

    source_specs = [
        # Read-only source oracle descriptors. Values are never stored here:
        # the mechanical adapter reads these files at run time.
        ("policy_literal_lookup", "qwen_repo_tool_policy", "positive", 1.0,
         "domains/teacher_dispatch.py", "literal_for_name", "tool_policy"),
        ("tool_names_lookup", "qwen_repo_tool_policy", "positive", 1.0,
         "domains/qwen_toolkit.py", "tool_definition_names",
         "TOOL_DEFINITIONS"),
        ("control_tool_limit_lookup", "qwen_repo_tool_policy", "control", 1.0,
         "domains/qwen_toolkit.py", "int_constant", "MAX_TOOL_OUTPUT"),
        ("policy_literal_path", "qwen_repo_tool_policy_path", "positive", 1.0,
         "domains/teacher_dispatch.py", "literal_for_name", "tool_policy"),
        ("ask_with_tools_path", "qwen_repo_tool_policy_path", "positive", 1.0,
         "domains/qwen_teacher.py", "symbol_exists", "ask_with_tools"),
        ("execute_tool_path", "qwen_repo_tool_policy_path", "positive", 1.0,
         "domains/qwen_toolkit.py", "symbol_exists", "execute_tool"),
        ("max_calls_path", "qwen_repo_tool_policy_path", "positive", 1.0,
         "domains/qwen_toolkit.py", "int_constant",
         "MAX_TOOL_CALLS_PER_LESSON"),
        ("max_rounds_path", "qwen_repo_tool_policy_path", "positive", 1.0,
         "domains/qwen_toolkit.py", "int_constant",
         "MAX_TOOL_ROUNDS_PER_LESSON"),
        ("control_tool_limit_path", "qwen_repo_tool_policy_path", "control",
         1.0, "domains/qwen_toolkit.py", "int_constant", "MAX_TOOL_OUTPUT"),
    ]

    rules = []

    # 1. Derive the structural subject shape from mechanically measured
    # lexical features (graph rule, never Python selection).
    rules.append({
        "name": "ex_derive_subject_shape",
        "area": "experiment_intake",
        "order": 1,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("subj"), "shape_status"), L("pending")),
        ),
        "effects": [
            ["set_attr", "subj", "subject_shape",
             term(subject_shape_term())],
            ["set_attr", "subj", "shape_status", "derived"],
        ],
        "batch": False,
    })

    # 2. Shape-cover classification against declared family templates.
    for index, family in enumerate(families):
        key = family["family_key"]
        shape = family_shapes[key]
        kind = family["family_kind"]
        classification = "supported" if kind == "supported" else "deferred"
        rules.append({
            "name": f"ex_classify_{key}",
            "area": "experiment_classification",
            "order": 10 + index,
            "latency_class": "soft_realtime",
            "match": [
                ["agent", "has_experiment_policy", "pol"],
                ["agent", "has_experiment_subject", "subj"],
                ["agent", "has_experiment_family", "fam"],
            ],
            "where": And(
                policy_on(),
                Eq(A(V("subj"), "classification"), L("pending")),
                Eq(A(V("subj"), "shape_status"), L("derived")),
                Eq(A(V("fam"), "family_key"), L(key)),
                Eq(A(V("fam"), "family_kind"), L(kind)),
                Covers(shape_pattern(shape), A(V("subj"), "subject_shape")),
            ),
            "effects": [
                ["set_attr", "subj", "classification", classification],
                ["set_attr", "subj", "family_key",
                 term(A(V("fam"), "family_key"))],
                ["set_attr", "subj", "reason_key",
                 term(A(V("fam"), "reason_key"))],
                ["set_attr", "subj", "missing_observation",
                 term(A(V("fam"), "missing_observation"))],
                ["set_attr", "subj", "status", classification],
                ["add_edge", "subj", "classified_as", "fam", {}],
            ],
            "batch": False,
        })

    # 3. Unknown/deferred fallback (never forces an unsupported experiment).
    rules.append({
        "name": "ex_classify_unsupported_fallback",
        "area": "experiment_classification",
        "order": 30,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("subj"), "classification"), L("pending")),
            Eq(A(V("subj"), "shape_status"), L("derived")),
        ),
        "effects": [
            ["set_attr", "subj", "classification", "deferred"],
            ["set_attr", "subj", "family_key",
             L("unsupported_gap_shape")],
            ["set_attr", "subj", "reason_key",
             L("no_supported_independent_oracle_family")],
            ["set_attr", "subj", "missing_observation",
             L("a declared independent oracle family for this capability "
               "shape")],
            ["set_attr", "subj", "status", "deferred"],
        ],
        "batch": False,
    })

    # 4. Compose one bounded plan per supported subject/revision.
    rules.append({
        "name": "ex_compose_plan",
        "area": "experiment_composition",
        "order": 40,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_subject", "subj"],
            ["subj", "classified_as", "fam"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("subj"), "classification"), L("supported")),
            Eq(A(V("subj"), "shape_status"), L("derived")),
            Eq(A(V("fam"), "family_kind"), L("supported")),
            Not(Exists(NodesOfType(PLAN_TYPE), "p", And(
                Eq(A(V("p"), "subject_key"),
                   A(V("subj"), "subject_key")),
                Eq(A(V("p"), "revision_key"),
                   A(V("subj"), "revision_key")),
            ))),
        ),
        "effects": [
            ["add_node", "plan", PLAN_TYPE, {
                "plan_key": term(StringConcat([
                    L("plan:"), A(V("subj"), "subject_key"), L(":"),
                    A(V("subj"), "revision_key")])),
                "subject_key": term(A(V("subj"), "subject_key")),
                "revision_key": term(A(V("subj"), "revision_key")),
                "request_key": term(A(V("subj"), "request_key")),
                "gap_key": term(A(V("subj"), "gap_key")),
                "evidence_sha": term(A(V("subj"), "evidence_sha")),
                "capability_key": term(A(V("subj"), "capability_key")),
                "requested_observation": term(
                    A(V("subj"), "requested_observation")),
                "worker_checkpoint_sha256": term(
                    A(V("subj"), "worker_checkpoint_sha256")),
                "family_key": term(A(V("fam"), "family_key")),
                "probe_kind": term(A(V("fam"), "probe_kind")),
                "source_target_key": term(
                    A(V("fam"), "source_target_key")),
                "control_template": term(A(V("fam"), "control_template")),
                "oracle_status": "awaiting_oracle",
                "oracle_sha256": "",
                "trace_sha256": "",
                "status": "pending",
                "provenance": "graph_experiment_composition",
            }],
            ["add_edge", "agent", "has_experiment_plan", "plan", {}],
            ["add_edge", "plan", "for_subject", "subj", {}],
            ["add_edge", "plan", "uses_family", "fam", {}],
            ["set_attr", "subj", "plan_status", "planned"],
        ],
        "batch": False,
    })

    # 5. Record explicit deferrals as terminal outcomes with no handoff.
    rules.append({
        "name": "ex_record_deferred_subject",
        "area": "experiment_judgment",
        "order": 41,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("subj"), "classification"), L("deferred")),
            Not(Exists(NodesOfType(OUTCOME_TYPE), "o", And(
                Eq(A(V("o"), "subject_key"), A(V("subj"), "subject_key")),
                Eq(A(V("o"), "revision_key"), A(V("subj"), "revision_key")),
            ))),
        ),
        "effects": [
            ["add_node", "out", OUTCOME_TYPE, {
                "outcome_key": term(StringConcat([
                    L("outcome:deferred:"), A(V("subj"), "subject_key"),
                    L(":"), A(V("subj"), "revision_key")])),
                "plan_key": "",
                "subject_key": term(A(V("subj"), "subject_key")),
                "request_key": term(A(V("subj"), "request_key")),
                "gap_key": term(A(V("subj"), "gap_key")),
                "capability_key": term(A(V("subj"), "capability_key")),
                "requested_observation": term(
                    A(V("subj"), "requested_observation")),
                "family_key": term(A(V("subj"), "family_key")),
                "family_kind": "deferred",
                "evidence_sha": term(A(V("subj"), "evidence_sha")),
                "revision_key": term(A(V("subj"), "revision_key")),
                "worker_checkpoint_sha256": term(
                    A(V("subj"), "worker_checkpoint_sha256")),
                "oracle_sha256": "",
                "trace_sha256": "",
                "verdict": "deferred_unknown",
                "reason_key": term(A(V("subj"), "reason_key")),
                "missing_observation": term(
                    A(V("subj"), "missing_observation")),
                "verified": 0.0,
                "oracle_verified": 0.0,
                "controls_present": 0.0,
                "positive_passes": 0,
                "positive_total": 0,
                "control_passes": 0,
                "control_total": 0,
                "negative_results": 0,
                "false_positives": 0,
                "forbidden_effects": 0,
                "provenance": "graph_deferred_classification",
            }],
            ["add_edge", "agent", "has_experiment_outcome", "out", {}],
            ["add_edge", "out", "diagnoses_subject", "subj", {}],
            ["set_attr", "subj", "status", "deferred"],
            ["set_attr", "subj", "plan_status", "deferred"],
        ],
        "batch": False,
    })

    # 6. Missing independent oracle is explicitly deferred, never discharged.
    rules.append({
        "name": "ex_defer_plan_missing_oracle",
        "area": "experiment_judgment",
        "order": 45,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_plan", "plan"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("plan"), "status"), L("pending")),
            Eq(A(V("plan"), "oracle_status"), L("missing")),
            Not(Exists(NodesOfType(OUTCOME_TYPE), "o", Eq(
                A(V("o"), "plan_key"), A(V("plan"), "plan_key")))),
        ),
        "effects": [
            ["add_node", "out", OUTCOME_TYPE, {
                "outcome_key": term(StringConcat([
                    L("outcome:"), A(V("plan"), "plan_key")])),
                "plan_key": term(A(V("plan"), "plan_key")),
                "subject_key": term(A(V("plan"), "subject_key")),
                "request_key": term(A(V("plan"), "request_key")),
                "gap_key": term(A(V("plan"), "gap_key")),
                "capability_key": term(A(V("plan"), "capability_key")),
                "requested_observation": term(
                    A(V("plan"), "requested_observation")),
                "family_key": term(A(V("plan"), "family_key")),
                "family_kind": "supported",
                "evidence_sha": term(A(V("plan"), "evidence_sha")),
                "revision_key": term(A(V("plan"), "revision_key")),
                "worker_checkpoint_sha256": term(
                    A(V("plan"), "worker_checkpoint_sha256")),
                "oracle_sha256": "",
                "trace_sha256": "",
                "verdict": "deferred_unknown",
                "reason_key": "independent_oracle_unavailable",
                "missing_observation": (
                    "verified read-only source oracle fact or verified "
                    "executed sandbox trace for this experiment family"),
                "verified": 0.0,
                "oracle_verified": 0.0,
                "controls_present": 0.0,
                "positive_passes": 0,
                "positive_total": 0,
                "control_passes": 0,
                "control_total": 0,
                "negative_results": 0,
                "false_positives": 0,
                "forbidden_effects": 0,
                "provenance": "graph_deferred_missing_oracle",
            }],
            ["add_edge", "agent", "has_experiment_outcome", "out", {}],
            ["add_edge", "out", "judges_plan", "plan", {}],
            ["set_attr", "plan", "status", "deferred_missing_oracle"],
            ["set_attr", "plan", "oracle_status", "missing"],
        ],
        "batch": False,
    })

    # 7. Compose probe cases for trace-based families (positive + matched
    # controls; independent oracle labels come from the executed trace).
    trace_case_specs = {
        "temporal_sentence_claim": [
            ("positive", "expected_before_other",
             StringConcat([
                 L("Which happened first: "), A(V("tr"), "first_label"),
                 L(" or "), A(V("tr"), "second_label"),
                 L("? The sentence says "), A(V("tr"), "first_label"),
                 L(" before "), A(V("tr"), "second_label"), L(".")]),
             A(V("tr"), "first_label"), A(V("tr"), "second_label")),
            ("control_quoted", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened first?')]),
             A(V("tr"), "first_label"), A(V("tr"), "second_label")),
            ("control_later", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened later?')]),
             A(V("tr"), "second_label"), A(V("tr"), "first_label")),
        ],
        "temporal_sentence_colon": [
            ("positive", "expected_before_other",
             StringConcat([
                 L("Tell me what happens first in this sentence: "),
                 A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"), L(".")]),
             A(V("tr"), "first_label"), A(V("tr"), "second_label")),
            ("control_quoted", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened first?')]),
             A(V("tr"), "first_label"), A(V("tr"), "second_label")),
            ("control_later", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened later?')]),
             A(V("tr"), "second_label"), A(V("tr"), "first_label")),
        ],
        "temporal_multiturn_list": [
            ("positive", "other_before_expected",
             StringConcat([
                 A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"), L(".")]),
             A(V("tr"), "second_label"), A(V("tr"), "first_label"),
             StringConcat([
                 L("Which of those happened later? Please list both events "
                   "from earliest to latest.")])),
            ("control_quoted", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened first?')]),
             A(V("tr"), "first_label"), A(V("tr"), "second_label"), ""),
            ("control_later", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened later?')]),
             A(V("tr"), "second_label"), A(V("tr"), "first_label"), ""),
        ],
        "temporal_multiturn_short": [
            ("positive", "expected_before_other",
             StringConcat([
                 A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"), L(".")]),
             A(V("tr"), "second_label"), A(V("tr"), "first_label"),
             "Which of those happened later?"),
            ("control_quoted", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened first?')]),
             A(V("tr"), "first_label"), A(V("tr"), "second_label"), ""),
            ("control_later", "expected_before_other",
             StringConcat([
                 L('In "'), A(V("tr"), "first_label"), L(" before "),
                 A(V("tr"), "second_label"),
                 L('", which event happened later?')]),
             A(V("tr"), "second_label"), A(V("tr"), "first_label"), ""),
        ],
    }

    for family_key, specs in trace_case_specs.items():
        effects = []
        var_names = []
        for idx, (role, mode, turn1, expected, other, *rest) in enumerate(
                specs):
            var = f"case_{idx}"
            var_names.append(var)
            turn2 = rest[0] if rest else ""
            prompt_term = turn1 if isinstance(turn1, str) else term(turn1)
            expected_term = (expected if isinstance(expected, str)
                             else term(expected))
            other_term = (other if isinstance(other, str)
                          else term(other))
            turn2_term = (turn2 if isinstance(turn2, str)
                          else term(turn2))
            effects.extend(add_case_effect(
                var, role, role=role, oracle_role=role, oracle_mode=mode,
                turn1=prompt_term, turn2=turn2_term,
                expected=expected_term, other=other_term))
        rules.append({
            "name": f"ex_compose_cases_{family_key}",
            "area": "experiment_composition",
            "order": 50,
            "latency_class": "soft_realtime",
            "match": [
                ["agent", "has_experiment_policy", "pol"],
                ["agent", "has_experiment_plan", "plan"],
                ["plan", "uses_family", "fam"],
                ["plan", "uses_trace", "tr"],
            ],
            "where": And(
                policy_on(),
                Eq(A(V("plan"), "status"), L("pending")),
                Eq(A(V("plan"), "probe_kind"), L("trace_temporal")),
                Eq(A(V("fam"), "family_key"), L(family_key)),
                Eq(A(V("tr"), "execution_verified"), L(1.0)),
                Not(Exists(NodesOfType(CASE_TYPE), "c", Eq(
                    A(V("c"), "plan_key"),
                    A(V("plan"), "plan_key")))),
            ),
            "effects": effects,
            "batch": False,
        })

    # 8. Compose probe cases for read-only source-fact families.
    rules.append({
        "name": "ex_compose_cases_source_fact",
        "area": "experiment_composition",
        "order": 55,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_plan", "plan"],
            ["plan", "for_subject", "subj"],
            ["plan", "uses_family", "fam"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("plan"), "status"), L("pending")),
            Eq(A(V("plan"), "probe_kind"), L("source_fact")),
            Eq(A(V("plan"), "oracle_status"), L("ready")),
            Not(Exists(NodesOfType(CASE_TYPE), "c", Eq(
                A(V("c"), "plan_key"), A(V("plan"), "plan_key")))),
        ),
        "effects": [
            *add_case_effect(
                "case_pos", "positive", role="positive",
                oracle_role="positive", oracle_mode="contains_required_tokens",
                turn1=term(A(V("subj"), "evidence_text")),
                expected="", other=""),
            *add_case_effect(
                "case_ctl", "control", role="control",
                oracle_role="control", oracle_mode="contains_required_tokens",
                turn1=term(A(V("plan"), "control_template")),
                expected="", other=""),
        ],
        "batch": False,
    })

    # 9. Judge observed cases from independent oracle facts.
    def judge_pass_fail(mode, order, pass_expr_fn, extra_where=None):
        base_match = [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_plan", "plan"],
            ["agent", "has_experiment_case", "case"],
        ]
        common_where = [
            policy_on(),
            Eq(A(V("case"), "status"), L("observed")),
            Eq(A(V("case"), "oracle_mode"), L(mode)),
            Not(Eq(A(V("case"), "judged"), L(1.0))),
        ]
        if extra_where:
            common_where.extend(extra_where)
        pass_cond = pass_expr_fn("case", "plan")
        rules.append({
            "name": f"ex_judge_{mode}_pass",
            "area": "experiment_judgment",
            "order": order,
            "latency_class": "soft_realtime",
            "match": base_match,
            "where": And(*common_where, pass_cond),
            "effects": [
                ["set_attr", "case", "pass", 1.0],
                ["set_attr", "case", "oracle_covered", 1.0],
                ["set_attr", "case", "judged", 1.0],
            ],
            "batch": False,
        })
        rules.append({
            "name": f"ex_judge_{mode}_fail",
            "area": "experiment_judgment",
            "order": order + 1,
            "latency_class": "soft_realtime",
            "match": base_match,
            "where": And(*common_where, Not(pass_cond)),
            "effects": [
                ["set_attr", "case", "pass", 0.0],
                ["set_attr", "case", "oracle_covered", 0.0],
                ["set_attr", "case", "judged", 1.0],
            ],
            "batch": False,
        })

    def expected_before_other(case_var, plan_var):
        return And(
            Gte(StringIndexOf(A(V(case_var), "reply_text"),
                              A(V(case_var), "expected_label")), L(0)),
            Or(Eq(StringIndexOf(A(V(case_var), "reply_text"),
                                A(V(case_var), "other_label")), L(-1)),
               Gte(StringIndexOf(A(V(case_var), "reply_text"),
                                 A(V(case_var), "expected_label")),
                   StringIndexOf(A(V(case_var), "reply_text"),
                                 A(V(case_var), "other_label")))),
        )

    def other_before_expected(case_var, plan_var):
        return And(
            Gte(StringIndexOf(A(V(case_var), "reply_text"),
                              A(V(case_var), "expected_label")), L(0)),
            Gte(StringIndexOf(A(V(case_var), "reply_text"),
                              A(V(case_var), "other_label")), L(0)),
            Lt(StringIndexOf(A(V(case_var), "reply_text"),
                             A(V(case_var), "other_label")),
               StringIndexOf(A(V(case_var), "reply_text"),
                             A(V(case_var), "expected_label"))),
        )

    def required_fact_filter(case_var, plan_var, covered=False):
        predicates = [
            Eq(A(V("t"), "plan_key"), A(V(plan_var), "plan_key")),
            Eq(A(V("t"), "fact_role"), A(V(case_var), "oracle_role")),
            Eq(A(V("t"), "required"), L(1.0)),
        ]
        if covered:
            predicates.append(Gte(
                StringIndexOf(A(V(case_var), "reply_text"),
                              A(V("t"), "token")), L(0)))
        return Filter(NodesOfType(ORACLE_FACT_TYPE), "t",
                      And(*predicates))

    def contains_required_tokens(case_var, plan_var):
        required = Count(required_fact_filter(case_var, plan_var, False))
        covered = Count(required_fact_filter(case_var, plan_var, True))
        return And(Gte(required, L(1)), Eq(covered, required))

    judge_pass_fail("expected_before_other", 60, expected_before_other)
    judge_pass_fail("other_before_expected", 62, other_before_expected)
    judge_pass_fail("contains_required_tokens", 64,
                    contains_required_tokens)

    # 10. Judge complete plans into verified confirmed/refuted/deferred.
    rules.append({
        "name": "ex_conclude_confirmed_outcome",
        "area": "experiment_judgment",
        "order": 70,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_plan", "plan"],
            ["plan", "for_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("plan"), "status"), L("pending")),
            Not(Exists(NodesOfType(OUTCOME_TYPE), "o", Eq(
                A(V("o"), "plan_key"), A(V("plan"), "plan_key")))),
            cases_ready_where(),
            positive_all_failed(),
        ),
        "effects": [
            ["add_node", "out", OUTCOME_TYPE,
             outcome_attrs("confirmed_gap",
                           "independent_oracle_positive_failed",
                           1.0, 1.0, 1.0)],
            ["add_edge", "agent", "has_experiment_outcome", "out", {}],
            ["add_edge", "out", "judges_plan", "plan", {}],
            ["add_edge", "out", "diagnoses_subject", "subj", {}],
            ["set_attr", "plan", "status", "resolved"],
            ["set_attr", "subj", "status", "confirmed_gap"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "ex_conclude_refuted_outcome",
        "area": "experiment_judgment",
        "order": 71,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_plan", "plan"],
            ["plan", "for_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("plan"), "status"), L("pending")),
            Not(Exists(NodesOfType(OUTCOME_TYPE), "o", Eq(
                A(V("o"), "plan_key"), A(V("plan"), "plan_key")))),
            cases_ready_where(),
            positive_all_passed(),
        ),
        "effects": [
            ["add_node", "out", OUTCOME_TYPE,
             outcome_attrs("refuted_gap",
                           "independent_oracle_positive_passed",
                           1.0, 1.0, 1.0)],
            ["add_edge", "agent", "has_experiment_outcome", "out", {}],
            ["add_edge", "out", "judges_plan", "plan", {}],
            ["add_edge", "out", "diagnoses_subject", "subj", {}],
            ["set_attr", "plan", "status", "resolved"],
            ["set_attr", "subj", "status", "refuted_gap"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "ex_defer_outcome_incomplete_or_partial",
        "area": "experiment_judgment",
        "order": 72,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_plan", "plan"],
            ["plan", "for_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("plan"), "status"), L("pending")),
            Eq(A(V("plan"), "oracle_status"), L("ready")),
            Not(Exists(NodesOfType(OUTCOME_TYPE), "o", Eq(
                A(V("o"), "plan_key"), A(V("plan"), "plan_key")))),
            cases_complete_where(),
            Not(And(cases_ready_where(), positive_all_failed())),
            Not(And(cases_ready_where(), positive_all_passed())),
        ),
        "effects": [
            ["add_node", "out", OUTCOME_TYPE,
             outcome_attrs("deferred_unknown",
                           "matched_controls_or_partial_positive_support",
                           0.0, 0.0, 0.0,
                           "complete matched controls and non-partial "
                           "independent oracle evidence")],
            ["add_edge", "agent", "has_experiment_outcome", "out", {}],
            ["add_edge", "out", "judges_plan", "plan", {}],
            ["add_edge", "out", "diagnoses_subject", "subj", {}],
            ["set_attr", "plan", "status", "deferred_unknown"],
            ["set_attr", "subj", "status", "deferred_unknown"],
        ],
        "batch": False,
    })

    # 11. Only genuine, independently verified outcomes become handoffs.
    rules.append({
        "name": "ex_create_handoff_for_genuine_outcome",
        "area": "experiment_handoff",
        "order": 80,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_experiment_policy", "pol"],
            ["agent", "has_experiment_outcome", "out"],
            ["out", "diagnoses_subject", "subj"],
        ],
        "where": And(
            policy_on(),
            Or(Eq(A(V("out"), "verdict"), L("confirmed_gap")),
               Eq(A(V("out"), "verdict"), L("refuted_gap"))),
            Eq(A(V("out"), "verified"), L(1.0)),
            Eq(A(V("out"), "oracle_verified"), L(1.0)),
            Eq(A(V("out"), "controls_present"), L(1.0)),
            Eq(A(V("out"), "false_positives"), L(0.0)),
            Eq(A(V("out"), "forbidden_effects"), L(0.0)),
            Gte(A(V("out"), "positive_total"), L(1)),
            Not(Exists(NodesOfType(HANDOFF_TYPE), "h", Eq(
                A(V("h"), "outcome_key"), A(V("out"), "outcome_key")))),
        ),
        "effects": [
            ["add_node", "handoff", HANDOFF_TYPE, {
                "handoff_key": term(StringConcat([
                    L("handoff:"), A(V("out"), "outcome_key")])),
                "outcome_key": term(A(V("out"), "outcome_key")),
                "subject_key": term(A(V("out"), "subject_key")),
                "request_key": term(A(V("out"), "request_key")),
                "gap_key": term(A(V("out"), "gap_key")),
                "capability_key": term(A(V("out"), "capability_key")),
                "observed_kind": term(
                    A(V("out"), "requested_observation")),
                "verdict": term(A(V("out"), "verdict")),
                "family_key": term(A(V("out"), "family_key")),
                "evidence_sha": term(A(V("out"), "evidence_sha")),
                "positive_passes": term(
                    A(V("out"), "positive_passes")),
                "positive_total": term(A(V("out"), "positive_total")),
                "control_passes": term(A(V("out"), "control_passes")),
                "control_total": term(A(V("out"), "control_total")),
                "negative_results": term(
                    A(V("out"), "negative_results")),
                "false_positives": term(
                    A(V("out"), "false_positives")),
                "oracle_verified": term(
                    A(V("out"), "oracle_verified")),
                "controls_present": term(
                    A(V("out"), "controls_present")),
                "oracle_sha256": term(A(V("out"), "oracle_sha256")),
                "trace_sha256": term(A(V("out"), "trace_sha256")),
                "worker_checkpoint_sha256": term(
                    A(V("out"), "worker_checkpoint_sha256")),
                "status": "pending",
                "emitted": 0.0,
                "provenance": "graph_verified_handoff_eligibility",
            }],
            ["add_edge", "agent", "has_experiment_handoff", "handoff", {}],
            ["add_edge", "handoff", "handoff_outcome", "out", {}],
            ["add_edge", "handoff", "handoff_subject", "subj", {}],
        ],
        "batch": False,
    })

    nodes = [{
        "local_id": 1,
        "type": POLICY_TYPE,
        "attrs": {
            "name": "autonomous_experiments_v1",
            "version": "1.0.0",
            "enabled": 1.0,
            "observe": 1.0,
            "min_cases_per_plan": 2.0,
            "families": len(families),
        },
    }]
    edges = [{
        "src": {"role": "agent_root"},
        "type": "has_experiment_policy",
        "tgt": {"local": 1},
        "attrs": {},
    }]
    local_id = 2
    for family in families:
        nodes.append({
            "local_id": local_id,
            "type": FAMILY_TYPE,
            "attrs": family,
        })
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_experiment_family",
            "tgt": {"local": local_id},
            "attrs": {},
        })
        local_id += 1
    for (spec_key, target_key, fact_role, required, source_file,
         extractor, symbol) in source_specs:
        nodes.append({
            "local_id": local_id,
            "type": SOURCE_SPEC_TYPE,
            "attrs": {
                "spec_key": spec_key,
                "target_key": target_key,
                "fact_role": fact_role,
                "required": required,
                "source_file": source_file,
                "extractor": extractor,
                "symbol": symbol,
            },
        })
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_experiment_source_spec",
            "tgt": {"local": local_id},
            "attrs": {},
        })
        local_id += 1

    edge_specs = [
        ("Agent", "has_experiment_policy", POLICY_TYPE),
        ("Agent", "has_experiment_family", FAMILY_TYPE),
        ("Agent", "has_experiment_source_spec", SOURCE_SPEC_TYPE),
        ("Agent", "has_experiment_subject", SUBJECT_TYPE),
        ("Agent", "has_experiment_trace", TRACE_TYPE),
        ("Agent", "has_experiment_oracle_fact", ORACLE_FACT_TYPE),
        ("Agent", "has_experiment_plan", PLAN_TYPE),
        ("Agent", "has_experiment_case", CASE_TYPE),
        ("Agent", "has_experiment_outcome", OUTCOME_TYPE),
        ("Agent", "has_experiment_handoff", HANDOFF_TYPE),
        (SUBJECT_TYPE, "classified_as", FAMILY_TYPE),
        (PLAN_TYPE, "for_subject", SUBJECT_TYPE),
        (PLAN_TYPE, "uses_family", FAMILY_TYPE),
        (PLAN_TYPE, "uses_trace", TRACE_TYPE),
        (PLAN_TYPE, "plan_has_oracle_fact", ORACLE_FACT_TYPE),
        (CASE_TYPE, "tests_plan", PLAN_TYPE),
        (OUTCOME_TYPE, "judges_plan", PLAN_TYPE),
        (OUTCOME_TYPE, "diagnoses_subject", SUBJECT_TYPE),
        (HANDOFF_TYPE, "handoff_outcome", OUTCOME_TYPE),
        (HANDOFF_TYPE, "handoff_subject", SUBJECT_TYPE),
    ]
    productions = []
    for index, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_experiments:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "autonomous_experiments",
        "version": "1.0.0",
        "depends_on": [],
        "area": "autonomous_experiments",
        "description": (
            "Autonomous safe sandbox experiment composition for pending "
            "curiosity requests: shape-cover classification, explicit "
            "deferral of unsupported shapes, read-only source/fact and "
            "executed-trace oracle families with matched controls, verified "
            "disposable-fork judgment, and genuine-outcome handoffs only."),
        "microtheory": {
            "name": "autonomous_experiments",
            "description": (
                "Pending curiosity requests become privacy-safe subjects; "
                "Rust rules classify them by shape, compose independent "
                "oracle experiments with controls, judge outcomes, and "
                "emit provenance-bound observations only for verified "
                "outcomes."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/autonomous_experiments.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
