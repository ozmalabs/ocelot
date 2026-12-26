#!/usr/bin/env python3
"""Emit seeds/autonomous_experiment_refinement_verified_handoff.json.

Additive guarded consumer for a COPY of curiosity state.  It consumes only
audited, fully validated refinement outcomes (provenance_verified=0 and
audited_verified=1) and never trusts generic provenance-verified records.
Prior quarantines, unrelated gaps and prior retained knowledge are untouched.
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "seeds/autonomous_experiment_refinement_verified_handoff.json"
SEED_ID = "autonomous_experiment_refinement_verified_handoff"
POLICY_TYPE = "RefinementVerifiedHandoffPolicy"


def V(n): return {"type": "Var", "name": n}
def L(v): return {"type": "Lit", "value": v}
def A(n, k): return {"type": "Attr", "node": V(n), "key": k}
def Eq(a, b): return {"type": "Eq", "a": a, "b": b}
def And(*i): return {"type": "And", "items": list(i)}
def Not(a): return {"type": "Not", "arg": a}
def Exists(src, var, pred): return {"type": "Exists", "source": src, "var_name": var, "predicate": pred}
def NodesOfType(t): return {"type": "NodesOfType", "node_type": t}
def StringConcat(parts): return {"type": "StringConcat", "parts": parts}
def term(v): return {"__term__": v}


def build():
    rules = []
    base_match = [
        ["agent", "has_refinement_verified_handoff_policy", "pol"],
        ["agent", "has_curiosity_observation_request", "req"],
        ["agent", "has_curiosity_external_observation", "ob"],
        ["ob", "responds_to_request", "req"],
        ["agent", "has_curiosity_gap", "gap"],
        ["gap", "requests_observation", "req"],
        ["agent", "has_curiosity_investigation", "inv"],
        ["inv", "about_gap", "gap"],
    ]
    base_guard = And(
        Eq(A("pol", "enabled"), L(1.0)),
        Eq(A("pol", "observe"), L(1.0)),
        Eq(A("ob", "audited_verified"), L(1.0)),
        Eq(A("ob", "provenance_verified"), L(0.0)),
        Eq(A("ob", "fully_validated"), L(1.0)),
        Eq(A("ob", "oracle_verified"), L(1.0)),
        Eq(A("ob", "controls_present"), L(1.0)),
        Eq(A("ob", "false_positives"), L(0.0)),
        Eq(A("req", "status"), L("pending")),
    )
    wit_key = StringConcat([L("wit:refine:"), A("ob", "observation_key")])
    concl_key = StringConcat([L("concl:refine:"), A("ob", "observation_key")])
    know_key = StringConcat([L("know:refine:"), A("ob", "observation_key")])

    rules.append({
        "name": "ervh_confirm_gap_from_fully_validated_observation",
        "area": "experiment_refinement_verified_handoff",
        "order": 90,
        "latency_class": "soft_realtime",
        "match": base_match,
        "where": And(
            base_guard,
            Eq(A("ob", "outcome_verdict"), L("confirmed_gap")),
            Not(Exists(NodesOfType("CuriosityConclusion"), "c",
                       Eq(A("c", "conclusion_key"), concl_key))),
        ),
        "effects": [
            ["add_node", "wit", "CuriosityWitness", {
                "witness_key": term(wit_key),
                "kind": "independent_refinement_oracle_witness",
                "observation_key": term(A("ob", "observation_key")),
                "provenance": "graph_refinement_verified_handoff",
                "status": "verified",
            }],
            ["add_edge", "agent", "has_curiosity_witness", "wit", {}],
            ["add_edge", "wit", "witnessed_external_observation", "ob", {}],
            ["add_node", "conc", "CuriosityConclusion", {
                "conclusion_key": term(concl_key),
                "observation_key": term(A("ob", "observation_key")),
                "outcome": "independent_oracle_refinement_gap_confirmed",
                "provenance": "graph_refinement_verified_handoff",
                "status": "verified",
            }],
            ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
            ["add_edge", "conc", "concluded_investigation", "inv", {}],
            ["add_edge", "conc", "concluded_gap", "gap", {}],
            ["add_edge", "conc", "concluded_from_observation", "ob", {}],
            ["add_node", "know", "CuriosityRetainedKnowledge", {
                "knowledge_key": term(know_key),
                "observation_key": term(A("ob", "observation_key")),
                "supported_template_key": "independent_oracle_refinement_gap_confirmed",
                "checkpoint_sha256": term(A("ob", "worker_checkpoint_sha256")),
                "oracle_sha256": term(A("ob", "oracle_sha256")),
                "trace_sha256": term(A("ob", "trace_sha256")),
                "reopen_policy": "new_evidence_digest_only",
                "provenance": "graph_refinement_verified_handoff",
                "status": "retained",
            }],
            ["add_edge", "agent", "has_curiosity_retained_knowledge", "know", {}],
            ["add_edge", "know", "retained_from_investigation", "inv", {}],
            ["add_edge", "know", "retained_from_gap", "gap", {}],
            ["add_edge", "know", "retained_from_observation", "ob", {}],
            ["add_edge", "gap", "produced_retained_knowledge", "know", {}],
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_by_observation_key",
             term(A("ob", "observation_key"))],
            ["set_attr", "gap", "status", "investigated_gap_confirmed"],
            ["set_attr", "gap", "reopened", 1.0],
            ["set_attr", "gap", "reopen_observation_key",
             term(A("ob", "observation_key"))],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
            ["add_edge", "gap", "reopened_by_observation", "ob", {}],
        ],
        "batch": False,
    })
    rules.append({
        "name": "ervh_refute_gap_from_fully_validated_observation",
        "area": "experiment_refinement_verified_handoff",
        "order": 91,
        "latency_class": "soft_realtime",
        "match": base_match,
        "where": And(
            base_guard,
            Eq(A("ob", "outcome_verdict"), L("refuted_gap")),
            Not(Exists(NodesOfType("CuriosityConclusion"), "c",
                       Eq(A("c", "conclusion_key"), concl_key))),
        ),
        "effects": [
            ["add_node", "wit", "CuriosityWitness", {
                "witness_key": term(wit_key),
                "kind": "independent_refinement_oracle_witness",
                "observation_key": term(A("ob", "observation_key")),
                "provenance": "graph_refinement_verified_handoff",
                "status": "verified",
            }],
            ["add_edge", "agent", "has_curiosity_witness", "wit", {}],
            ["add_edge", "wit", "witnessed_external_observation", "ob", {}],
            ["add_node", "conc", "CuriosityConclusion", {
                "conclusion_key": term(concl_key),
                "observation_key": term(A("ob", "observation_key")),
                "outcome": "independent_oracle_refinement_gap_refuted",
                "provenance": "graph_refinement_verified_handoff",
                "status": "verified",
            }],
            ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
            ["add_edge", "conc", "concluded_investigation", "inv", {}],
            ["add_edge", "conc", "concluded_gap", "gap", {}],
            ["add_edge", "conc", "concluded_from_observation", "ob", {}],
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_by_observation_key",
             term(A("ob", "observation_key"))],
            ["set_attr", "gap", "status", "refuted_current_worker_answers"],
            ["set_attr", "gap", "reopened", 1.0],
            ["set_attr", "gap", "reopen_observation_key",
             term(A("ob", "observation_key"))],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
            ["add_edge", "gap", "reopened_by_observation", "ob", {}],
        ],
        "batch": False,
    })
    rules.append({
        "name": "ervh_supersede_retained_on_refuted_observation",
        "area": "experiment_refinement_verified_handoff",
        "order": 92,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_refinement_verified_handoff_policy", "pol"],
            ["agent", "has_curiosity_external_observation", "ob"],
            ["agent", "has_curiosity_gap", "gap"],
            ["agent", "has_curiosity_retained_knowledge", "know"],
            ["know", "retained_from_gap", "gap"],
        ],
        "where": And(
            Eq(A("pol", "enabled"), L(1.0)),
            Eq(A("ob", "audited_verified"), L(1.0)),
            Eq(A("ob", "fully_validated"), L(1.0)),
            Eq(A("ob", "outcome_verdict"), L("refuted_gap")),
            Eq(A("know", "status"), L("retained")),
        ),
        "effects": [
            ["set_attr", "know", "status", "superseded_by_fresh_evidence"],
        ],
        "batch": False,
    })

    nodes = [{
        "local_id": 1,
        "type": POLICY_TYPE,
        "attrs": {
            "name": "autonomous_experiment_refinement_verified_handoff_v1",
            "version": "1.0.0",
            "enabled": 1.0,
            "observe": 1.0,
            "producer": "ocelot-autonomous-experiment-refinement",
            "source": "independent_oracle_refinement_verdict.v1",
        },
    }]
    edges = [{"src": {"role": "agent_root"},
              "type": "has_refinement_verified_handoff_policy",
              "tgt": {"local": 1}, "attrs": {}}]
    edge_specs = [
        ("Agent", "has_refinement_verified_handoff_policy", POLICY_TYPE),
        ("Agent", "has_curiosity_observation_request", "CuriosityObservationRequest"),
        ("Agent", "has_curiosity_external_observation", "CuriosityExternalObservation"),
        ("CuriosityExternalObservation", "responds_to_request", "CuriosityObservationRequest"),
        ("Agent", "has_curiosity_gap", "CuriosityGap"),
        ("CuriosityGap", "requests_observation", "CuriosityObservationRequest"),
        ("Agent", "has_curiosity_investigation", "CuriosityInvestigation"),
        ("CuriosityInvestigation", "about_gap", "CuriosityGap"),
        ("Agent", "has_curiosity_witness", "CuriosityWitness"),
        ("CuriosityWitness", "witnessed_external_observation", "CuriosityExternalObservation"),
        ("Agent", "has_curiosity_conclusion", "CuriosityConclusion"),
        ("CuriosityConclusion", "concluded_investigation", "CuriosityInvestigation"),
        ("CuriosityConclusion", "concluded_gap", "CuriosityGap"),
        ("CuriosityConclusion", "concluded_from_observation", "CuriosityExternalObservation"),
        ("Agent", "has_curiosity_retained_knowledge", "CuriosityRetainedKnowledge"),
        ("CuriosityRetainedKnowledge", "retained_from_investigation", "CuriosityInvestigation"),
        ("CuriosityRetainedKnowledge", "retained_from_gap", "CuriosityGap"),
        ("CuriosityRetainedKnowledge", "retained_from_observation", "CuriosityExternalObservation"),
        ("CuriosityGap", "produced_retained_knowledge", "CuriosityRetainedKnowledge"),
        ("CuriosityGap", "reopened_by_observation", "CuriosityExternalObservation"),
        ("CuriosityRetainedKnowledge", "retained_from_gap", "CuriosityGap"),
    ]
    productions = [{
        "provenance": f"autonomous_experiment_refinement_verified_handoff:edge-{i}",
        "src": {"type": s, "var": "s"},
        "edge_type": e,
        "tgt": {"type": t, "var": "t"},
    } for i, (s, e, t) in enumerate(edge_specs)]
    return {
        "id": SEED_ID,
        "version": "1.0.0",
        "depends_on": [],
        "area": SEED_ID,
        "description": (
            "Additive audited consumer for fully validated refinement "
            "outcomes on a COPY of curiosity state; generic provenance is "
            "insufficient, prior quarantines and unrelated knowledge stay."),
        "microtheory": {"name": SEED_ID,
                        "description": "audited refinement verdict -> curiosity witness/conclusion"},
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(OUT)
