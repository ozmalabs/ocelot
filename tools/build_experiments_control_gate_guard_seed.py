#!/usr/bin/env python3
"""Emit seeds/experiments_control_gate_guard.json (additive guard upgrade).

The upstream experiments seed emits ``confirmed_gap`` / ``refuted_gap`` and
handoffs without comparing ``control_passes`` to ``control_total``.  This
separately deployable guard bundle adds fail-closed graph rules that quarantine
any confident verdict whose matched controls are missing or incomplete (and its
handoffs), and marks fully controlled outcomes trusted.  Installed before the
existing handoff rule order (80), it prevents future failed controls from
becoming trusted diagnoses.  A read-only review CLI and guarded apply/rollback
live in ``scripts/ocelot_experiments_control_gate_guard.py``.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY_TYPE = "ExperimentsControlGateGuardPolicy"
TEMPLATE_TYPE = "ExperimentsControlGateGuardTemplate"
TEMPLATE_KEY = "experiments_control_gate_guard_v1"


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


def And(*items):
    return {"type": "And", "items": list(items)}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Not(arg):
    return {"type": "Not", "arg": arg}


def rule(name, match, where, effects, *, order):
    return {
        "name": name,
        "area": "experiments_control_gate_guard",
        "order": order,
        "latency_class": "soft_realtime",
        "match": match,
        "where": where,
        "effects": effects,
        "batch": False,
    }


def _policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "fail_closed"), L(1.0)))


def _controls_ok(node):
    return And(
        Eq(A(node, "controls_present"), L(1.0)),
        Gte(A(node, "control_total"), L(1)),
        Eq(A(node, "control_passes"), A(node, "control_total")),
        Eq(A(node, "false_positives"), L(0.0)),
        Eq(A(node, "forbidden_effects"), L(0.0)),
    )


def _confidence_ok(node, verdict):
    return Or(
        And(Eq(verdict, L("confirmed_gap")),
            Eq(A(node, "positive_passes"), L(0.0)),
            Gte(A(node, "positive_total"), L(1))),
        And(Eq(verdict, L("refuted_gap")),
            Gt(A(node, "positive_passes"), L(0.0)),
            Gte(A(node, "positive_total"), L(1))),
    )


def build_rules():
    rules = []
    out = V("out")
    verdict = A(out, "verdict")
    confident = Or(Eq(verdict, L("confirmed_gap")),
                   Eq(verdict, L("refuted_gap")))
    trusted = And(_controls_ok(out), _confidence_ok(out, verdict))

    rules.append(rule(
        "ecg_quarantine_untrusted_outcome",
        [["agent", "has_experiments_control_gate_guard_policy", "pol"],
         ["agent", "has_experiment_outcome", "out"]],
        And(
            _policy_on(),
            confident,
            Not(trusted),
            Not(Eq(A(out, "guard_quarantined"), L(1.0))),
        ),
        [
            ["set_attr", "out", "guard_quarantined", 1.0],
            ["set_attr", "out", "trusted", 0.0],
            ["set_attr", "out", "guard_original_verdict",
             {"__term__": A(out, "verdict")}],
            ["set_attr", "out", "verdict", "deferred_unknown"],
            ["set_attr", "out", "guard_control_gate",
             "failed_quarantined"],
            ["set_attr", "out", "guard_reason",
             "controls_missing_or_not_all_passed_or_positive_gate_failed"],
            ["set_attr", "out", "salvaged_from_untrusted_verdict", 1.0],
        ],
        order=75,
    ))
    rules.append(rule(
        "ecg_trust_controlled_outcome",
        [["agent", "has_experiments_control_gate_guard_policy", "pol"],
         ["agent", "has_experiment_outcome", "out"]],
        And(
            _policy_on(),
            confident,
            trusted,
            Not(Eq(A(out, "guard_quarantined"), L(1.0))),
            Not(Eq(A(out, "trusted"), L(1.0))),
        ),
        [
            ["set_attr", "out", "trusted", 1.0],
            ["set_attr", "out", "guard_control_gate", "passed"],
            ["set_attr", "out", "guard_checked", 1.0],
        ],
        order=76,
    ))

    handoff = V("handoff")
    rules.append(rule(
        "ecg_quarantine_handoff_from_quarantined_outcome",
        [["agent", "has_experiments_control_gate_guard_policy", "pol"],
         ["agent", "has_experiment_handoff", "handoff"],
         ["handoff", "handoff_outcome", "out"]],
        And(
            _policy_on(),
            Eq(A(out, "guard_quarantined"), L(1.0)),
            Not(Eq(A(handoff, "guard_quarantined"), L(1.0))),
        ),
        [
            ["set_attr", "handoff", "guard_quarantined", 1.0],
            ["set_attr", "handoff", "trusted", 0.0],
            ["set_attr", "handoff", "guard_original_verdict",
             {"__term__": A(handoff, "verdict")}],
            ["set_attr", "handoff", "verdict", "deferred_unknown"],
            ["set_attr", "handoff", "guard_control_gate",
             "failed_quarantined"],
            ["set_attr", "handoff", "guard_reason",
             "linked_outcome_control_gate_failed"],
            ["set_attr", "handoff", "salvaged_from_untrusted_verdict", 1.0],
        ],
        order=77,
    ))

    h_verdict = A(handoff, "verdict")
    h_confident = Or(Eq(h_verdict, L("confirmed_gap")),
                     Eq(h_verdict, L("refuted_gap")))
    h_trusted = And(_controls_ok(handoff),
                    _confidence_ok(handoff, h_verdict))
    rules.append(rule(
        "ecg_quarantine_untrusted_handoff_direct",
        [["agent", "has_experiments_control_gate_guard_policy", "pol"],
         ["agent", "has_experiment_handoff", "handoff"]],
        And(
            _policy_on(),
            h_confident,
            Not(h_trusted),
            Not(Eq(A(handoff, "guard_quarantined"), L(1.0))),
        ),
        [
            ["set_attr", "handoff", "guard_quarantined", 1.0],
            ["set_attr", "handoff", "trusted", 0.0],
            ["set_attr", "handoff", "guard_original_verdict",
             {"__term__": A(handoff, "verdict")}],
            ["set_attr", "handoff", "verdict", "deferred_unknown"],
            ["set_attr", "handoff", "guard_control_gate",
             "failed_quarantined"],
            ["set_attr", "handoff", "guard_reason",
             "handoff_controls_missing_or_not_all_passed"],
            ["set_attr", "handoff", "salvaged_from_untrusted_verdict", 1.0],
        ],
        order=78,
    ))
    rules.append(rule(
        "ecg_trust_controlled_handoff",
        [["agent", "has_experiments_control_gate_guard_policy", "pol"],
         ["agent", "has_experiment_handoff", "handoff"],
         ["handoff", "handoff_outcome", "out"]],
        And(
            _policy_on(),
            Eq(A(out, "trusted"), L(1.0)),
            Not(Eq(A(handoff, "guard_quarantined"), L(1.0))),
            Not(Eq(A(handoff, "trusted"), L(1.0))),
        ),
        [
            ["set_attr", "handoff", "trusted", 1.0],
            ["set_attr", "handoff", "guard_control_gate", "passed"],
            ["set_attr", "handoff", "guard_checked", 1.0],
        ],
        order=79,
    ))
    return rules


def build():
    rules = build_rules()
    nodes = [
        {
            "local_id": 1,
            "type": POLICY_TYPE,
            "attrs": {
                "name": "experiments_control_gate_guard",
                "version": "1.0.0",
                "enabled": 1.0,
                "fail_closed": 1.0,
                "privacy": "hashes_counts_structural_only",
            },
        },
        {
            "local_id": 2,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": TEMPLATE_KEY,
                "rule_bundle_json": json.dumps(
                    rules, sort_keys=True, separators=(",", ":")),
                "rule_names_json": json.dumps(
                    [r["name"] for r in rules]),
                "source": "seed:experiments_control_gate_guard",
            },
        },
    ]
    edges = [
        {"src": {"role": "agent_root"},
         "type": "has_experiments_control_gate_guard_policy",
         "tgt": {"local": 1}, "attrs": {}},
        {"src": {"role": "agent_root"},
         "type": "has_experiments_control_gate_guard_template",
         "tgt": {"local": 2}, "attrs": {}},
    ]
    edge_specs = [
        ("Agent", "has_experiments_control_gate_guard_policy",
         POLICY_TYPE),
        ("Agent", "has_experiments_control_gate_guard_template",
         TEMPLATE_TYPE),
    ]
    productions = [
        {
            "provenance": f"experiments_control_gate_guard:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        }
        for index, (src, edge_type, tgt) in enumerate(edge_specs)
    ]
    return {
        "id": "experiments_control_gate_guard",
        "version": "1.0.0",
        "depends_on": [],
        "area": "experiments_control_gate_guard",
        "description": (
            "Additive fail-closed graph guard for the experiments control "
            "gate: quarantines confident diagnoses and handoffs whose matched "
            "controls are missing/incomplete and marks fully controlled ones "
            "trusted; ordered before existing handoff creation."),
        "microtheory": {
            "name": "experiments_control_gate_guard",
            "description": (
                "A confirmed or refuted gap is trusted only when matched "
                "controls are present and all passed; failed controls are "
                "quarantined as deferred_unknown, never trusted diagnoses."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/experiments_control_gate_guard.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False, sort_keys=True)
        + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
