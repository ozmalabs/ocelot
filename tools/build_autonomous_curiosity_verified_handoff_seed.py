#!/usr/bin/env python3
"""Emit seeds/autonomous_curiosity_verified_handoff.json (graph data only).

Additive guarded consumer for the curiosity investigator.  Upstream
``cur_fulfill_request_from_external_observation`` treats any provenance-
verified observation as new evidence and closes the gap without judging the
observed outcome.  This seed is loaded onto a *copy* of curiosity state by
the migration tool; it only consumes observations carrying an audited
experiment-outcome payload and leaves the generic provenance gate disabled
(``provenance_verified = 0``) so unsupported/partial observations cannot
discharge a gap.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "VerifiedHandoffPolicy"
CONCLUSION_TYPE = "CuriosityConclusion"
RETAINED_TYPE = "CuriosityRetainedKnowledge"
WITNESS_TYPE = "CuriosityWitness"

PRODUCER = "ocelot-autonomous-experiments"


def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": node, "key": key}


def Eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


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


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "observe"), L(1.0)))


def build():
    common_match = [
        ["agent", "has_verified_handoff_policy", "pol"],
        ["agent", "has_curiosity_observation_request", "req"],
        ["agent", "has_curiosity_external_observation", "ob"],
        ["ob", "responds_to_request", "req"],
        ["agent", "has_curiosity_gap", "gap"],
        ["gap", "requests_observation", "req"],
        ["agent", "has_curiosity_investigation", "inv"],
        ["inv", "about_gap", "gap"],
    ]
    common_where = [
        policy_on(),
        Eq(A(V("ob"), "audited_verified"), L(1.0)),
        Eq(A(V("ob"), "producer"), L(PRODUCER)),
        Eq(A(V("ob"), "observed_kind"),
           A(V("req"), "requested_observation")),
        Eq(A(V("ob"), "request_key"), A(V("req"), "request_key")),
        Eq(A(V("ob"), "gap_key"), A(V("gap"), "gap_key")),
        Eq(A(V("ob"), "oracle_verified"), L(1.0)),
        Eq(A(V("ob"), "controls_present"), L(1.0)),
        Eq(A(V("ob"), "false_positives"), L(0.0)),
        Gte(A(V("ob"), "positive_total"), L(1)),
        Gte(A(V("ob"), "control_total"), L(1)),
        Not(Eq(A(V("gap"), "status"), L("stale_closed"))),
        Not(Exists(NodesOfType(WITNESS_TYPE), "w", Eq(
            A(V("w"), "external_observation_key"),
            A(V("ob"), "observation_key")))),
        Not(Exists(NodesOfType(CONCLUSION_TYPE), "c", Eq(
            A(V("c"), "external_observation_key"),
            A(V("ob"), "observation_key")))),
    ]

    witness_effects = lambda: [
        ["add_node", "wit", WITNESS_TYPE, {
            "witness_key": term(StringConcat([
                L("wit:indep:"), A(V("ob"), "observation_key")])),
            "external_observation_key": term(
                A(V("ob"), "observation_key")),
            "request_key": term(A(V("req"), "request_key")),
            "gap_key": term(A(V("gap"), "gap_key")),
            "status": "verified",
            "kind": "independent_oracle_witness",
            "observed_kind": term(A(V("ob"), "observed_kind")),
            "experiment_family": term(
                A(V("ob"), "experiment_family")),
            "provenance": "graph_verified_handoff",
        }],
        ["add_edge", "agent", "has_curiosity_witness", "wit", {}],
        ["add_edge", "wit", "witnessed_external_observation", "ob", {}],
    ]

    def conclusion_effects(outcome):
        return [
            ["add_node", "conc", CONCLUSION_TYPE, {
                "conclusion_key": term(StringConcat([
                    L("concl:indep:"), A(V("ob"), "observation_key")])),
                "conclusion_investigation_key": term(
                    A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("gap"), "gap_key")),
                "external_observation_key": term(
                    A(V("ob"), "observation_key")),
                "outcome": outcome,
                "experiment_family": term(
                    A(V("ob"), "experiment_family")),
                "positive_passes": term(
                    A(V("ob"), "positive_passes")),
                "positive_total": term(
                    A(V("ob"), "positive_total")),
                "control_passes": term(
                    A(V("ob"), "control_passes")),
                "control_total": term(
                    A(V("ob"), "control_total")),
                "false_positives": term(
                    A(V("ob"), "false_positives")),
                "provenance": "graph_verified_handoff_judgment",
            }],
            ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
            ["add_edge", "conc", "concluded_investigation", "inv", {}],
            ["add_edge", "conc", "concluded_gap", "gap", {}],
            ["add_edge", "conc", "concluded_from_observation", "ob", {}],
        ]

    rules = []

    # 1. Confirmed independent-oracle gap -> verified conclusion + retained
    #    diagnosis bound to the observed worker checkpoint hash.
    rules.append({
        "name": "cvh_confirm_gap_from_verified_observation",
        "area": "verified_handoff_consumer",
        "order": 90,
        "latency_class": "soft_realtime",
        "match": common_match,
        "where": And(
            *common_where,
            Eq(A(V("ob"), "outcome_verdict"), L("confirmed_gap")),
            Eq(A(V("ob"), "positive_passes"), L(0.0)),
            Lt(A(V("ob"), "positive_passes"),
               A(V("ob"), "positive_total")),
        ),
        "effects": [
            *witness_effects(),
            *conclusion_effects("independent_oracle_gap_confirmed"),
            ["add_node", "know", RETAINED_TYPE, {
                "knowledge_key": term(StringConcat([
                    L("know:indep:"), A(V("ob"), "observation_key")])),
                "status": "retained",
                "capability_key": term(A(V("ob"), "capability_key")),
                "probe_family": "independent_oracle_sandbox_experiment",
                "supported_template_key": "independent_oracle_gap_confirmed",
                "falsified_task_template_key": term(StringConcat([
                    L("independent_oracle:"),
                    A(V("ob"), "experiment_family")])),
                "shape_pattern": term(A(V("gap"), "shape_instance")),
                "source_gap_key": term(A(V("gap"), "gap_key")),
                "source_investigation_key": term(
                    A(V("inv"), "investigation_key")),
                "source_observation_key": term(
                    A(V("ob"), "observation_key")),
                "experiment_family": term(
                    A(V("ob"), "experiment_family")),
                "evidence_sha": term(A(V("ob"), "evidence_sha")),
                "checkpoint_sha256": term(
                    A(V("ob"), "worker_checkpoint_sha256")),
                "oracle_sha256": term(A(V("ob"), "oracle_sha256")),
                "trace_sha256": term(A(V("ob"), "trace_sha256")),
                "provenance": "graph_verified_handoff_retention",
                "inverse_action": "withdraw_retained_knowledge",
                "reopen_policy": "new_evidence_digest_only",
            }],
            ["add_edge", "agent", "has_curiosity_retained_knowledge",
             "know", {}],
            ["add_edge", "know", "retained_from_investigation", "inv", {}],
            ["add_edge", "know", "retained_from_gap", "gap", {}],
            ["add_edge", "know", "retained_from_observation", "ob", {}],
            ["add_edge", "gap", "produced_retained_knowledge", "know", {}],
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_by_observation_key",
             term(A(V("ob"), "observation_key"))],
            ["set_attr", "gap", "status", "investigated_gap_confirmed"],
            ["set_attr", "gap", "reopened", 1.0],
            ["set_attr", "gap", "reopen_observation_key",
             term(A(V("ob"), "observation_key"))],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
            ["add_edge", "gap", "reopened_by_observation", "ob", {}],
        ],
        "batch": False,
    })

    # 2. Refuted independent-oracle gap -> close without retaining a repair
    #    diagnosis; the gap is reopened by the fresh observation and closed
    #    against the current worker answer.
    rules.append({
        "name": "cvh_refute_gap_from_verified_observation",
        "area": "verified_handoff_consumer",
        "order": 91,
        "latency_class": "soft_realtime",
        "match": common_match,
        "where": And(
            *common_where,
            Eq(A(V("ob"), "outcome_verdict"), L("refuted_gap")),
            Eq(A(V("ob"), "positive_passes"),
               A(V("ob"), "positive_total")),
        ),
        "effects": [
            *witness_effects(),
            *conclusion_effects("independent_oracle_gap_refuted"),
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_by_observation_key",
             term(A(V("ob"), "observation_key"))],
            ["set_attr", "gap", "status",
             "refuted_current_worker_answers"],
            ["set_attr", "gap", "reopened", 1.0],
            ["set_attr", "gap", "reopen_observation_key",
             term(A(V("ob"), "observation_key"))],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
            ["add_edge", "gap", "reopened_by_observation", "ob", {}],
        ],
        "batch": False,
    })

    # 3. New refuting evidence supersedes stale retained knowledge for the
    #    same gap; unrelated gaps/knowledge are untouched.
    rules.append({
        "name": "cvh_supersede_retained_on_refuted_observation",
        "area": "verified_handoff_consumer",
        "order": 92,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_verified_handoff_policy", "pol"],
            ["agent", "has_curiosity_external_observation", "ob"],
            ["agent", "has_curiosity_gap", "gap"],
            ["agent", "has_curiosity_retained_knowledge", "know"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("ob"), "audited_verified"), L(1.0)),
            Eq(A(V("ob"), "outcome_verdict"), L("refuted_gap")),
            Eq(A(V("ob"), "gap_key"), A(V("gap"), "gap_key")),
            Eq(A(V("know"), "source_gap_key"),
               A(V("gap"), "gap_key")),
            Eq(A(V("know"), "status"), L("retained")),
        ),
        "effects": [
            ["set_attr", "know", "status",
             "superseded_by_fresh_evidence"],
        ],
        "batch": False,
    })

    nodes = [{
        "local_id": 1,
        "type": POLICY_TYPE,
        "attrs": {
            "name": "autonomous_curiosity_verified_handoff_v1",
            "version": "1.0.0",
            "enabled": 1.0,
            "observe": 1.0,
            "producer": PRODUCER,
            "source": "independent_oracle_sandbox_experiment.v1",
        },
    }]
    edges = [{
        "src": {"role": "agent_root"},
        "type": "has_verified_handoff_policy",
        "tgt": {"local": 1},
        "attrs": {},
    }]
    edge_specs = [
        ("Agent", "has_verified_handoff_policy", POLICY_TYPE),
        ("Agent", "has_curiosity_observation_request",
         "CuriosityObservationRequest"),
        ("Agent", "has_curiosity_external_observation",
         "CuriosityExternalObservation"),
        ("CuriosityExternalObservation", "responds_to_request",
         "CuriosityObservationRequest"),
        ("Agent", "has_curiosity_gap", "CuriosityGap"),
        ("CuriosityGap", "requests_observation",
         "CuriosityObservationRequest"),
        ("Agent", "has_curiosity_investigation", "CuriosityInvestigation"),
        ("CuriosityInvestigation", "about_gap", "CuriosityGap"),
        ("Agent", "has_curiosity_witness", WITNESS_TYPE),
        ("CuriosityWitness", "witnessed_external_observation",
         "CuriosityExternalObservation"),
        ("Agent", "has_curiosity_conclusion", CONCLUSION_TYPE),
        ("CuriosityConclusion", "concluded_investigation",
         "CuriosityInvestigation"),
        ("CuriosityConclusion", "concluded_gap", "CuriosityGap"),
        ("CuriosityConclusion", "concluded_from_observation",
         "CuriosityExternalObservation"),
        ("Agent", "has_curiosity_retained_knowledge", RETAINED_TYPE),
        ("CuriosityRetainedKnowledge", "retained_from_investigation",
         "CuriosityInvestigation"),
        ("CuriosityRetainedKnowledge", "retained_from_gap", "CuriosityGap"),
        ("CuriosityRetainedKnowledge", "retained_from_observation",
         "CuriosityExternalObservation"),
        ("CuriosityGap", "produced_retained_knowledge", RETAINED_TYPE),
        ("CuriosityGap", "reopened_by_observation",
         "CuriosityExternalObservation"),
    ]
    productions = []
    for index, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_curiosity_verified_handoff:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "autonomous_curiosity_verified_handoff",
        "version": "1.0.0",
        "depends_on": [],
        "area": "autonomous_curiosity_verified_handoff",
        "description": (
            "Additive guarded migration consumer for curiosity observation "
            "handoffs: consumes only audited provenance-bound verified "
            "outcome records from the autonomous experiment module, creates "
            "verified conclusions/diagnoses, and leaves unsupported or "
            "partial observations unable to discharge gaps."),
        "microtheory": {
            "name": "autonomous_curiosity_verified_handoff",
            "description": (
                "Separates generic provenance from audited outcome "
                "verification so only independently measured outcomes can "
                "reopen and close curiosity gaps."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/autonomous_curiosity_verified_handoff.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
