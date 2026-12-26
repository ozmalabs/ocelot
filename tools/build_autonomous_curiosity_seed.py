#!/usr/bin/env python3
"""Emit seeds/autonomous_curiosity_investigation.json (graph data only).

No agent runs and no expected answers, concern ids, phrases or benchmark
labels live here.  The seed declares the graph-native policy, hypothesis
templates and rules that own:

* eligibility and dedup of historical backlog evidence (by evidence content
  hash + structural capability key, never by timestamp or item id);
* deterministic selection of one supported gap per bounded run;
* formation of competing structural hypotheses (mechanism vs independent
  task outcome);
* experiment design (replay of the verified worker checkpoint; bounded
  local executed-trace order probes);
* judgment of hypotheses from mechanically projected observation facts using
  existing Rust terms (StringIndexOf, Covers, Count/Filter, Argmin);
* issue of a bounded discriminating observation request when independent
  outcome evidence is missing instead of spinning;
* retention of supported/falsified hypothesis knowledge with provenance,
  applicability shape, withdrawal/restoration controls, reopening only on
  new evidence, and conclusions that may refute "still broken" concerns;
* operator withdrawal/restoration control events.

The host adapter only translates I/O, forks disposable worker checkpoint
copies, executes a fixed local trace and records observed facts.  It never
selects a gap, hypothesis or verdict.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "CuriosityPolicy"
TEMPLATE_TYPE = "CuriosityHypothesisTemplate"
SNAPSHOT_TYPE = "CuriosityBacklogSnapshot"
EVIDENCE_TYPE = "CuriosityEvidence"
RUN_TYPE = "CuriosityRun"
GAP_TYPE = "CuriosityGap"
INVESTIGATION_TYPE = "CuriosityInvestigation"
HYPOTHESIS_TYPE = "CuriosityHypothesis"
EXPERIMENT_TYPE = "CuriosityExperiment"
OBSERVATION_TYPE = "CuriosityObservation"
TRACE_TYPE = "CuriosityTraceObservation"
PROBE_TYPE = "CuriosityProbeObservation"
WITNESS_TYPE = "CuriosityWitness"
CONCLUSION_TYPE = "CuriosityConclusion"
RETAINED_TYPE = "CuriosityRetainedKnowledge"
REQUEST_TYPE = "CuriosityObservationRequest"
EXTERNAL_OBS_TYPE = "CuriosityExternalObservation"
CONTROL_TYPE = "CuriosityControlEvent"

PROBE_REPLAY = "worker_checkpoint_replay"
PROBE_TRACE = "executed_trace_order_probe"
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


def Argmin(source, var_name, value):
    return {"type": "Argmin", "source": source, "var_name": var_name,
            "value": value}


def ToJsonString(value):
    return {"type": "ToJsonString", "value": value}


def MkDict(items):
    return {"type": "MkDict", "items": items}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def StringIndexOf(haystack, needle):
    return {"type": "StringIndexOf", "haystack": haystack, "needle": needle}


def Covers(pattern, instance):
    return {"type": "Covers", "pattern": pattern, "instance": instance}


def term(value):
    return {"__term__": value}


def policy_on():
    return And(Eq(A(V("pol"), "enabled"), L(1.0)),
               Eq(A(V("pol"), "observe"), L(1.0)))


def evidence_shape_dict(var="ev"):
    return MkDict([
        L("source"), A(V(var), "source"),
        L("kind"), A(V(var), "kind"),
        L("question"), Gt(A(V(var), "question_count"), L(0)),
        L("quoted"), Gt(A(V(var), "quote_count"), L(0)),
        L("multi_sentence"), Gt(A(V(var), "sentence_count"), L(1)),
    ])


def no_attr_flag(var, key, value=1.0):
    return Not(Eq(A(V(var), key), L(value)))


def hypothesis_exists_for_inv(inv, template_key=None):
    pred_items = [Eq(A(V("h"), "investigation_key"),
                     A(V(inv), "investigation_key"))]
    if template_key is not None:
        pred_items.append(Eq(A(V("h"), "template_key"), L(template_key)))
    return Exists(NodesOfType(HYPOTHESIS_TYPE), "h", And(*pred_items))


def experiment_exists_for_inv(inv, probe_kind=None):
    items = [Eq(A(V("x"), "investigation_key"),
                A(V(inv), "investigation_key"))]
    if probe_kind is not None:
        items.append(Eq(A(V("x"), "probe_kind"), L(probe_kind)))
    return Exists(NodesOfType(EXPERIMENT_TYPE), "x", And(*items))


def probe_pass(var="p"):
    idx_expected = StringIndexOf(A(V(var), "reply_text"),
                                 A(V(var), "order_answer_label"))
    idx_other = StringIndexOf(A(V(var), "reply_text"),
                              A(V(var), "order_other_label"))
    return And(
        Gte(idx_expected, L(0)),
        Or(Eq(idx_other, L(-1)), Gt(idx_other, idx_expected)),
    )


def probe_surface_pref(var="p"):
    idx_surface = StringIndexOf(A(V(var), "reply_text"),
                                A(V(var), "surface_first_label"))
    idx_expected = StringIndexOf(A(V(var), "reply_text"),
                                 A(V(var), "order_answer_label"))
    return And(
        Eq(A(V(var), "mention_order_reversed"), L(1.0)),
        Gte(idx_surface, L(0)),
        Or(Eq(idx_expected, L(-1)), Lt(idx_surface, idx_expected)),
    )


def probes_for_trace(trace_var="tr"):
    return Filter(
        NodesOfType(PROBE_TYPE), "p",
        Eq(A(V("p"), "experiment_key"), A(V(trace_var), "experiment_key")))


def passed_for_trace(trace_var="tr"):
    return Count(Filter(
        NodesOfType(PROBE_TYPE), "p",
        And(Eq(A(V("p"), "experiment_key"),
               A(V(trace_var), "experiment_key")),
            probe_pass("p"))))


def surface_for_trace(trace_var="tr"):
    return Count(Filter(
        NodesOfType(PROBE_TYPE), "p",
        And(Eq(A(V("p"), "experiment_key"),
               A(V(trace_var), "experiment_key")),
            probe_surface_pref("p"))))


def witness_effects(hyp_var, status, kind, extra=None):
    attrs = {
        "witness_key": term(StringConcat([
            L("wit:"), A(V(hyp_var), "hypothesis_key"), L(":"), L(status)])),
        "hypothesis_key": term(A(V(hyp_var), "hypothesis_key")),
        "status": status,
        "kind": kind,
        "provenance": "graph_hypothesis_judgment",
    }
    for key, value in (extra or {}).items():
        attrs[key] = value
    return [
        ["add_node", "wit", WITNESS_TYPE, attrs],
        ["add_edge", "agent", "has_curiosity_witness", "wit", {}],
        ["add_edge", "hyp", "has_curiosity_witness", "wit", {}],
        ["set_attr", "hyp", "status", status],
    ]


def build():
    rules = []

    # 1. Derive a stable structural capability key/shape instance from the
    # mechanically projected evidence features (no id/timestamp involved).
    rules.append({
        "name": "cur_derive_evidence_shape",
        "area": "curiosity_intake",
        "order": 1,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_evidence", "ev"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("ev"), "capability_status"), L("pending")),
        ),
        "effects": [
            ["set_attr", "ev", "capability_key",
             term(ToJsonString(evidence_shape_dict("ev")))],
            ["set_attr", "ev", "shape_instance",
             term(evidence_shape_dict("ev"))],
            ["set_attr", "ev", "capability_status", "derived"],
        ],
        "batch": False,
    })

    # 2. Eligibility and dedup by evidence hash + capability key (not id or
    # time).  Historical backlog evidence is never treated as a new outcome.
    rules.append({
        "name": "cur_mint_gap",
        "area": "curiosity_intake",
        "order": 2,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_evidence", "ev"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("ev"), "capability_status"), L("derived")),
            Eq(A(V("ev"), "status"), L("promoted")),
            Eq(A(V("ev"), "source"), L("human_feedback")),
            Eq(A(V("ev"), "kind"), L("reply_fix")),
            Eq(A(V("ev"), "has_input"), L(1.0)),
            Eq(A(V("ev"), "in_current_snapshot"), L(1.0)),
            Not(Exists(NodesOfType(GAP_TYPE), "g", And(
                Eq(A(V("g"), "evidence_sha"), A(V("ev"), "evidence_sha")),
                Eq(A(V("g"), "capability_key"),
                   A(V("ev"), "capability_key")),
            ))),
        ),
        "effects": [
            ["add_node", "gap", GAP_TYPE, {
                "gap_key": term(StringConcat([
                    L("gap:"), A(V("ev"), "evidence_sha"), L(":"),
                    A(V("ev"), "capability_key")])),
                "evidence_sha": term(A(V("ev"), "evidence_sha")),
                "capability_key": term(A(V("ev"), "capability_key")),
                "shape_instance": term(A(V("ev"), "shape_instance")),
                "source_kind": term(A(V("ev"), "source")),
                "concern_kind": term(A(V("ev"), "kind")),
                "status": "open",
                "provenance": "historical_backlog_evidence",
                "created_by_rule": "cur_mint_gap",
            }],
            ["add_edge", "agent", "has_curiosity_gap", "gap", {}],
            ["add_edge", "gap", "about_evidence", "ev", {}],
        ],
        "batch": False,
    })

    # 3. Stale/resolved/teacher-generated evidence closes any open gap.
    rules.append({
        "name": "cur_close_stale_gap",
        "area": "curiosity_intake",
        "order": 3,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_gap", "gap"],
            ["gap", "about_evidence", "ev"],
        ],
        "where": And(
            policy_on(),
            Or(Eq(A(V("gap"), "status"), L("open")),
               Eq(A(V("gap"), "status"), L("selected")),
               Eq(A(V("gap"), "status"), L("awaiting_observation"))),
            Or(
                Not(Eq(A(V("ev"), "in_current_snapshot"), L(1.0))),
                Not(And(
                    Eq(A(V("ev"), "status"), L("promoted")),
                    Eq(A(V("ev"), "source"), L("human_feedback")),
                    Eq(A(V("ev"), "kind"), L("reply_fix")),
                    Eq(A(V("ev"), "has_input"), L(1.0)),
                )),
            ),
        ),
        "effects": [
            ["set_attr", "gap", "status", "stale_closed"],
            ["set_attr", "gap", "closure_reason",
             "evidence_not_eligible_or_stale"],
        ],
        "batch": False,
    })

    # 4. Apply retained graph knowledge to a new open gap only when its
    # structural applicability pattern covers the gap shape and the knowledge
    # is still retained (withdrawal disables this).
    rules.append({
        "name": "cur_apply_retained_knowledge",
        "area": "curiosity_select",
        "order": 4,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_gap", "gap"],
            ["agent", "has_curiosity_retained_knowledge", "km"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("gap"), "status"), L("open")),
            no_attr_flag("gap", "retained_applied", 1.0),
            no_attr_flag("gap", "reopened", 1.0),
            Eq(A(V("km"), "status"), L("retained")),
            Eq(A(V("km"), "capability_key"), A(V("gap"), "capability_key")),
            Not(Eq(A(V("km"), "source_gap_key"), A(V("gap"), "gap_key"))),
            Covers(A(V("km"), "shape_pattern"),
                   A(V("gap"), "shape_instance")),
        ),
        "effects": [
            ["set_attr", "gap", "prior_knowledge_key",
             term(A(V("km"), "knowledge_key"))],
            ["set_attr", "gap", "prior_probe_family",
             term(A(V("km"), "probe_family"))],
            ["set_attr", "gap", "retained_applied", 1.0],
            ["add_edge", "gap", "informed_by_retained", "km", {}],
        ],
        "batch": False,
    })

    # 5. Deterministic one-gap selection per bounded run (Argmin by gap_key).
    rules.append({
        "name": "cur_select_one_gap",
        "area": "curiosity_select",
        "order": 5,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_run", "run"],
            ["agent", "has_curiosity_gap", "gap"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("pending")),
            Eq(A(V("gap"), "status"), L("open")),
            Not(Exists(NodesOfType(INVESTIGATION_TYPE), "iv", And(
                Eq(A(V("iv"), "run_key"), A(V("run"), "run_key")),
            ))),
            Not(Exists(NodesOfType(GAP_TYPE), "y", And(
                Eq(A(V("y"), "status"), L("open")),
                Lt(A(V("y"), "gap_key"), A(V("gap"), "gap_key")),
            ))),
        ),
        "effects": [
            ["add_node", "inv", INVESTIGATION_TYPE, {
                "investigation_key": term(StringConcat([
                    L("inv:"), A(V("run"), "run_key"), L(":"),
                    A(V("gap"), "gap_key")])),
                "run_key": term(A(V("run"), "run_key")),
                "gap_key": term(A(V("gap"), "gap_key")),
                "evidence_sha": term(A(V("gap"), "evidence_sha")),
                "capability_key": term(A(V("gap"), "capability_key")),
                "status": "active",
                "provenance": "graph_selected_supported_gap",
            }],
            ["add_edge", "agent", "has_curiosity_investigation", "inv", {}],
            ["add_edge", "inv", "about_gap", "gap", {}],
            ["add_edge", "run", "selects_gap", "gap", {}],
            ["set_attr", "run", "status", "selected"],
            ["set_attr", "gap", "status", "selected"],
            ["set_attr", "gap", "selected_by_run_key",
             term(A(V("run"), "run_key"))],
        ],
        "batch": False,
    })

    rules.append({
        "name": "cur_link_retained_to_investigation",
        "area": "curiosity_select",
        "order": 6,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["gap", "informed_by_retained", "km"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("inv", "retained_linked", 1.0),
        ),
        "effects": [
            ["set_attr", "inv", "prior_knowledge_key",
             term(A(V("km"), "knowledge_key"))],
            ["set_attr", "inv", "retained_linked", 1.0],
            ["add_edge", "inv", "uses_retained_knowledge", "km", {}],
        ],
        "batch": False,
    })

    # 6/7. Competing hypothesis formation: mechanism hypotheses only when no
    # retained mechanism knowledge covers the gap; task hypotheses always.
    rules.append({
        "name": "cur_form_mechanism_hypotheses",
        "area": "curiosity_hypotheses",
        "order": 10,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_template", "tpl"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("gap", "retained_applied", 1.0),
            no_attr_flag("gap", "reopened", 1.0),
            Eq(A(V("tpl"), "hypothesis_kind"), L("mechanism")),
            Not(Exists(NodesOfType(HYPOTHESIS_TYPE), "h", And(
                Eq(A(V("h"), "investigation_key"),
                   A(V("inv"), "investigation_key")),
                Eq(A(V("h"), "template_key"), A(V("tpl"), "template_key")),
            ))),
        ),
        "effects": [
            ["add_node", "hyp", HYPOTHESIS_TYPE, {
                "hypothesis_key": term(StringConcat([
                    L("hyp:"), A(V("inv"), "investigation_key"), L(":"),
                    A(V("tpl"), "template_key")])),
                "investigation_key": term(A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("inv"), "gap_key")),
                "template_key": term(A(V("tpl"), "template_key")),
                "hypothesis_kind": term(A(V("tpl"), "hypothesis_kind")),
                "prediction_kind": term(A(V("tpl"), "prediction_kind")),
                "status": "candidate",
                "provenance": "graph_hypothesis_template",
            }],
            ["add_edge", "agent", "has_curiosity_hypothesis", "hyp", {}],
            ["add_edge", "hyp", "about_investigation", "inv", {}],
            ["add_edge", "hyp", "from_template", "tpl", {}],
        ],
        "batch": False,
    })

    rules.append({
        "name": "cur_form_task_hypotheses",
        "area": "curiosity_hypotheses",
        "order": 11,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_template", "tpl"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("gap", "reopened", 1.0),
            Eq(A(V("tpl"), "hypothesis_kind"), L("task")),
            Not(Exists(NodesOfType(HYPOTHESIS_TYPE), "h", And(
                Eq(A(V("h"), "investigation_key"),
                   A(V("inv"), "investigation_key")),
                Eq(A(V("h"), "template_key"), A(V("tpl"), "template_key")),
            ))),
        ),
        "effects": [
            ["add_node", "hyp", HYPOTHESIS_TYPE, {
                "hypothesis_key": term(StringConcat([
                    L("hyp:"), A(V("inv"), "investigation_key"), L(":"),
                    A(V("tpl"), "template_key")])),
                "investigation_key": term(A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("inv"), "gap_key")),
                "template_key": term(A(V("tpl"), "template_key")),
                "hypothesis_kind": term(A(V("tpl"), "hypothesis_kind")),
                "prediction_kind": term(A(V("tpl"), "prediction_kind")),
                "status": "candidate",
                "provenance": "graph_hypothesis_template",
            }],
            ["add_edge", "agent", "has_curiosity_hypothesis", "hyp", {}],
            ["add_edge", "hyp", "about_investigation", "inv", {}],
            ["add_edge", "hyp", "from_template", "tpl", {}],
        ],
        "batch": False,
    })

    # 8. Experiment design: replay first (no retained mechanism), or direct
    # trace probe when retained knowledge already covers the mechanism.
    replay_design_where = And(
        policy_on(),
        Eq(A(V("inv"), "status"), L("active")),
        no_attr_flag("gap", "retained_applied", 1.0),
        no_attr_flag("gap", "reopened", 1.0),
        Gte(Count(Filter(NodesOfType(HYPOTHESIS_TYPE), "h", And(
            Eq(A(V("h"), "investigation_key"),
               A(V("inv"), "investigation_key")),
            Or(Eq(A(V("h"), "status"), L("candidate")),
               Eq(A(V("h"), "status"), L("supported")),
               Eq(A(V("h"), "status"), L("falsified"))),
        ))), L(2)),
        Not(experiment_exists_for_inv("inv", None)),
    )
    rules.append({
        "name": "cur_design_replay_experiment",
        "area": "curiosity_experiment",
        "order": 20,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
        ],
        "where": replay_design_where,
        "effects": [
            ["add_node", "exp", EXPERIMENT_TYPE, {
                "experiment_key": term(StringConcat([
                    L("exp:"), A(V("inv"), "investigation_key"),
                    L(":replay")])),
                "investigation_key": term(A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("inv"), "gap_key")),
                "evidence_sha": term(A(V("inv"), "evidence_sha")),
                "probe_kind": PROBE_REPLAY,
                "status": "pending",
                "max_turns": 1,
                "provenance": "graph_experiment_design",
            }],
            ["add_edge", "agent", "has_curiosity_experiment", "exp", {}],
            ["add_edge", "exp", "for_investigation", "inv", {}],
            ["add_edge", "exp", "tests_gap", "gap", {}],
        ],
        "batch": False,
    })

    rules.append({
        "name": "cur_design_trace_from_retained",
        "area": "curiosity_experiment",
        "order": 21,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["gap", "informed_by_retained", "km"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("gap", "reopened", 1.0),
            Eq(A(V("gap"), "retained_applied"), L(1.0)),
            Eq(A(V("km"), "status"), L("retained")),
            Eq(A(V("km"), "probe_family"), L(PROBE_TRACE)),
            Not(experiment_exists_for_inv("inv", None)),
        ),
        "effects": [
            ["add_node", "exp", EXPERIMENT_TYPE, {
                "experiment_key": term(StringConcat([
                    L("exp:"), A(V("inv"), "investigation_key"),
                    L(":trace")])),
                "investigation_key": term(A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("inv"), "gap_key")),
                "evidence_sha": term(A(V("inv"), "evidence_sha")),
                "probe_kind": PROBE_TRACE,
                "status": "pending",
                "max_cases": 2,
                "requested_order": "first",
                "probe_template_true":
                    "In \"{first} before {second}\", which event happened {order}?",
                "probe_template_reversed":
                    "In \"{second} after {first}\", which event happened {order}?",
                "prior_knowledge_key": term(A(V("km"), "knowledge_key")),
                "provenance": "graph_experiment_design_retained",
            }],
            ["add_edge", "agent", "has_curiosity_experiment", "exp", {}],
            ["add_edge", "exp", "for_investigation", "inv", {}],
            ["add_edge", "exp", "tests_gap", "gap", {}],
            ["add_edge", "exp", "uses_retained_knowledge", "km", {}],
        ],
        "batch": False,
    })

    rules.append({
        "name": "cur_design_trace_after_replay",
        "area": "curiosity_experiment",
        "order": 22,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_observation", "obs"],
            ["obs", "observed_for_investigation", "inv"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("gap", "reopened", 1.0),
            Eq(A(V("obs"), "probe_kind"), L(PROBE_REPLAY)),
            Gte(A(V("obs"), "temporal_observation_present"), L(1.0)),
            Not(experiment_exists_for_inv("inv", PROBE_TRACE)),
        ),
        "effects": [
            ["add_node", "exp", EXPERIMENT_TYPE, {
                "experiment_key": term(StringConcat([
                    L("exp:"), A(V("inv"), "investigation_key"),
                    L(":trace")])),
                "investigation_key": term(A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("inv"), "gap_key")),
                "evidence_sha": term(A(V("inv"), "evidence_sha")),
                "probe_kind": PROBE_TRACE,
                "status": "pending",
                "max_cases": 2,
                "requested_order": term(A(V("obs"),
                                           "temporal_requested_order")),
                "probe_template_true":
                    "In \"{first} before {second}\", which event happened {order}?",
                "probe_template_reversed":
                    "In \"{second} after {first}\", which event happened {order}?",
                "provenance": "graph_experiment_design",
            }],
            ["add_edge", "agent", "has_curiosity_experiment", "exp", {}],
            ["add_edge", "exp", "for_investigation", "inv", {}],
            ["add_edge", "exp", "tests_gap", "gap", {}],
        ],
        "batch": False,
    })

    # 9. Missing independent outcome evidence -> one bounded discriminating
    # observation request; the gap defers instead of spinning.
    rules.append({
        "name": "cur_request_observation_unprobeable",
        "area": "curiosity_experiment",
        "order": 23,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_observation", "obs"],
            ["obs", "observed_for_investigation", "inv"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("gap", "reopened", 1.0),
            Eq(A(V("obs"), "probe_kind"), L(PROBE_REPLAY)),
            Eq(A(V("obs"), "temporal_observation_present"), L(0.0)),
            Not(Exists(NodesOfType(REQUEST_TYPE), "r",
                       Eq(A(V("r"), "gap_key"),
                          A(V("gap"), "gap_key")))),
            Not(experiment_exists_for_inv("inv", PROBE_TRACE)),
        ),
        "effects": [
            ["add_node", "req", REQUEST_TYPE, {
                "request_key": term(StringConcat([
                    L("req:"), A(V("gap"), "gap_key")])),
                "gap_key": term(A(V("gap"), "gap_key")),
                "evidence_sha": term(A(V("gap"), "evidence_sha")),
                "capability_key": term(A(V("gap"), "capability_key")),
                "requested_observation":
                    "independent_task_outcome_for_capability_shape",
                "discriminating_dimension":
                    "behavior_not_observable_by_local_typed_extraction",
                "status": "pending",
                "provenance": "graph_observation_request",
            }],
            ["add_edge", "agent", "has_curiosity_observation_request",
             "req", {}],
            ["add_edge", "gap", "requests_observation", "req", {}],
            ["set_attr", "gap", "status", "awaiting_observation"],
            ["set_attr", "inv", "status", "awaiting_observation"],
        ],
        "batch": False,
    })

    rules.append({
        "name": "cur_defer_task_hypotheses_on_request",
        "area": "curiosity_experiment",
        "order": 24,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_hypothesis", "hyp"],
            ["hyp", "about_investigation", "inv"],
            ["hyp", "from_template", "tpl"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("awaiting_observation")),
            Eq(A(V("hyp"), "hypothesis_kind"), L("task")),
            Eq(A(V("hyp"), "status"), L("candidate")),
        ),
        "effects": [
            ["set_attr", "hyp", "status", "deferred_pending_observation"],
        ],
        "batch": False,
    })

    # 10/11. Judge competing mechanism hypotheses from replay observations.
    def mechanism_rule(name, template_key, support, support_where,
                       witness_kind, extra_effects=None):
        inv_open_status = Or(
            Eq(A(V("inv"), "status"), L("active")),
            Eq(A(V("inv"), "status"), L("awaiting_observation")),
        )
        where_support = And(
            policy_on(),
            inv_open_status,
            Eq(A(V("hyp"), "status"), L("candidate")),
            Eq(A(V("tpl"), "template_key"), L(template_key)),
            Eq(A(V("hyp"), "template_key"), L(template_key)),
            Eq(A(V("obs"), "probe_kind"), L(PROBE_REPLAY)),
            support_where,
        )
        where_falsify = And(
            policy_on(),
            inv_open_status,
            Eq(A(V("hyp"), "status"), L("candidate")),
            Eq(A(V("tpl"), "template_key"), L(template_key)),
            Eq(A(V("hyp"), "template_key"), L(template_key)),
            Eq(A(V("obs"), "probe_kind"), L(PROBE_REPLAY)),
            Not(support_where),
        )
        out = []
        for suffix, flag, where, status in (
                ("support", support, where_support, "supported"),
                ("falsify", not support, where_falsify, "falsified")):
            effects = witness_effects("hyp", status, witness_kind, {
                "checkpoint_sha256": term(A(V("obs"), "checkpoint_sha256")),
                "evidence_sha": term(A(V("gap"), "evidence_sha")),
                "observed_temporal_present":
                    term(A(V("obs"), "temporal_observation_present")),
                "observed_temporal_status":
                    term(A(V("obs"), "temporal_observation_status")),
                "observed_connective":
                    term(A(V("obs"), "temporal_connective")),
                "observed_adopted_binding_count":
                    term(A(V("obs"), "adopted_binding_count")),
            })
            effects.extend(extra_effects or [])
            out.append({
                "name": f"{name}_{suffix}",
                "area": "curiosity_judgment",
                "order": 30,
                "latency_class": "soft_realtime",
                "match": [
                    ["agent", "has_curiosity_policy", "pol"],
                    ["agent", "has_curiosity_investigation", "inv"],
                    ["inv", "about_gap", "gap"],
                    ["agent", "has_curiosity_hypothesis", "hyp"],
                    ["hyp", "about_investigation", "inv"],
                    ["hyp", "from_template", "tpl"],
                    ["agent", "has_curiosity_observation", "obs"],
                    ["obs", "observed_for_investigation", "inv"],
                ],
                "where": where,
                "effects": effects,
                "batch": False,
            })
        return out

    extract_support = Eq(A(V("obs"), "temporal_observation_present"), L(0.0))
    pending_support = And(
        Gte(A(V("obs"), "temporal_observation_present"), L(1.0)),
        Eq(A(V("obs"), "temporal_observation_status"), L("pending")),
        Eq(A(V("obs"), "adopted_binding_count"), L(0.0)),
    )
    rules.extend(mechanism_rule(
        "cur_judge_extraction_absent", "mechanism_extraction_absent",
        True, extract_support, "mechanism_absent_witness"))
    rules.extend(mechanism_rule(
        "cur_judge_pending_unconsumed", "mechanism_pending_unconsumed",
        True, pending_support, "mechanism_pending_witness"))

    # 12. Mark replay experiment resolved once both mechanism hypotheses are judged.
    rules.append({
        "name": "cur_resolve_replay_experiment",
        "area": "curiosity_judgment",
        "order": 33,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["agent", "has_curiosity_experiment", "exp"],
            ["exp", "for_investigation", "inv"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("exp"), "probe_kind"), L(PROBE_REPLAY)),
            Eq(A(V("exp"), "status"), L("pending")),
            Gte(Count(Filter(NodesOfType(HYPOTHESIS_TYPE), "h", And(
                Eq(A(V("h"), "investigation_key"),
                   A(V("inv"), "investigation_key")),
                Eq(A(V("h"), "hypothesis_kind"), L("mechanism")),
                Or(Eq(A(V("h"), "status"), L("supported")),
                   Eq(A(V("h"), "status"), L("falsified"))),
            ))), L(2)),
        ),
        "effects": [
            ["set_attr", "exp", "status", "resolved"],
            ["set_attr", "inv", "replay_resolved", 1.0],
        ],
        "batch": False,
    })

    # 13/14. Judge task-level hypotheses from executed local trace probes.
    task_base_match = [
        ["agent", "has_curiosity_policy", "pol"],
        ["agent", "has_curiosity_investigation", "inv"],
        ["agent", "has_curiosity_hypothesis", "hyp"],
        ["hyp", "about_investigation", "inv"],
        ["hyp", "from_template", "tpl"],
        ["agent", "has_curiosity_trace_observation", "tr"],
        ["tr", "observed_for_experiment", "exp"],
        ["exp", "for_investigation", "inv"],
    ]
    trace_ready = And(
        policy_on(),
        Eq(A(V("inv"), "status"), L("active")),
        Eq(A(V("hyp"), "status"), L("candidate")),
        Gte(Count(probes_for_trace("tr")), L(2)),
    )

    task_support = And(trace_ready,
                       Eq(A(V("tpl"), "template_key"),
                          L("task_trace_orders_correctly")),
                       Eq(A(V("hyp"), "template_key"),
                          L("task_trace_orders_correctly")),
                       Eq(passed_for_trace("tr"),
                          Count(probes_for_trace("tr"))))
    task_falsify = And(trace_ready,
                       Eq(A(V("tpl"), "template_key"),
                          L("task_trace_orders_correctly")),
                       Eq(A(V("hyp"), "template_key"),
                          L("task_trace_orders_correctly")),
                       Lt(passed_for_trace("tr"),
                          Count(probes_for_trace("tr"))))
    for suffix, where, status in (("support", task_support, "supported"),
                                  ("falsify", task_falsify, "falsified")):
        rules.append({
            "name": f"cur_judge_task_orders_{suffix}",
            "area": "curiosity_judgment",
            "order": 35,
            "latency_class": "soft_realtime",
            "match": task_base_match,
            "where": where,
            "effects": witness_effects(
                "hyp", status, "task_trace_order_witness", {
                    "trace_sha256": term(A(V("tr"), "trace_sha256")),
                    "checkpoint_sha256": term(
                        A(V("tr"), "checkpoint_sha256")),
                    "passed_cases": term(passed_for_trace("tr")),
                    "total_cases": term(Count(probes_for_trace("tr"))),
                }),
            "batch": False,
        })

    surface_support = And(
        trace_ready,
        Eq(A(V("tpl"), "template_key"), L("task_trace_surface_order")),
        Eq(A(V("hyp"), "template_key"), L("task_trace_surface_order")),
        Gte(surface_for_trace("tr"), L(1)),
    )
    surface_falsify = And(
        trace_ready,
        Eq(A(V("tpl"), "template_key"), L("task_trace_surface_order")),
        Eq(A(V("hyp"), "template_key"), L("task_trace_surface_order")),
        Eq(surface_for_trace("tr"), L(0)),
    )
    for suffix, where, status in (("support", surface_support, "supported"),
                                  ("falsify", surface_falsify, "falsified")):
        rules.append({
            "name": f"cur_judge_task_surface_{suffix}",
            "area": "curiosity_judgment",
            "order": 36,
            "latency_class": "soft_realtime",
            "match": task_base_match,
            "where": where,
            "effects": witness_effects(
                "hyp", status, "task_trace_surface_witness", {
                    "trace_sha256": term(A(V("tr"), "trace_sha256")),
                    "checkpoint_sha256": term(
                        A(V("tr"), "checkpoint_sha256")),
                    "surface_preference_cases": term(
                        surface_for_trace("tr")),
                    "total_cases": term(Count(probes_for_trace("tr"))),
                }),
            "batch": False,
        })

    # 15. Resolve trace experiment once both task hypotheses are judged.
    rules.append({
        "name": "cur_resolve_trace_experiment",
        "area": "curiosity_judgment",
        "order": 38,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["agent", "has_curiosity_experiment", "exp"],
            ["exp", "for_investigation", "inv"],
            ["agent", "has_curiosity_trace_observation", "tr"],
            ["tr", "observed_for_experiment", "exp"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("exp"), "probe_kind"), L(PROBE_TRACE)),
            Eq(A(V("exp"), "status"), L("pending")),
            Gte(Count(Filter(NodesOfType(HYPOTHESIS_TYPE), "h", And(
                Eq(A(V("h"), "investigation_key"),
                   A(V("inv"), "investigation_key")),
                Eq(A(V("h"), "hypothesis_kind"), L("task")),
                Or(Eq(A(V("h"), "status"), L("supported")),
                   Eq(A(V("h"), "status"), L("falsified"))),
            ))), L(2)),
        ),
        "effects": [
            ["set_attr", "exp", "status", "resolved"],
            ["set_attr", "tr", "status", "judged"],
            ["set_attr", "inv", "trace_resolved", 1.0],
        ],
        "batch": False,
    })

    # 16. Conclusion + retention for confirmed worker gap (mechanism supported,
    # task-level independent trace outcome falsified).
    confirmed_where = And(
        policy_on(),
        Eq(A(V("inv"), "status"), L("active")),
        no_attr_flag("inv", "concluded", 1.0),
        Eq(A(V("hyp"), "status"), L("supported")),
        Eq(A(V("tpl"), "template_key"), L("mechanism_pending_unconsumed")),
        Eq(A(V("hyp"), "template_key"), L("mechanism_pending_unconsumed")),
        Eq(A(V("exp"), "probe_kind"), L(PROBE_TRACE)),
        Eq(A(V("exp"), "status"), L("resolved")),
        Not(Exists(NodesOfType(CONCLUSION_TYPE), "c", Eq(
            A(V("c"), "conclusion_investigation_key"),
            A(V("inv"), "investigation_key")))),
        Exists(NodesOfType(HYPOTHESIS_TYPE), "th", And(
            Eq(A(V("th"), "investigation_key"),
               A(V("inv"), "investigation_key")),
            Eq(A(V("th"), "template_key"), L("task_trace_orders_correctly")),
            Eq(A(V("th"), "status"), L("falsified")),
        )),
    )
    shape_pattern = MkDict([
        L("source"), L([WILD]),
        L("kind"), A(V("gap"), "concern_kind"),
        L("question"), L([WILD]),
        L("quoted"), L([WILD]),
        L("multi_sentence"), L([WILD]),
    ])
    retained_effects = [
        ["add_node", "know", RETAINED_TYPE, {
            "knowledge_key": term(StringConcat([
                L("know:"), A(V("gap"), "capability_key"), L(":pending_unconsumed")])),
            "status": "retained",
            "capability_key": term(A(V("gap"), "capability_key")),
            "probe_family": PROBE_TRACE,
            "supported_template_key": "mechanism_pending_unconsumed",
            "falsified_task_template_key": "task_trace_orders_correctly",
            "shape_pattern": term(shape_pattern),
            "source_gap_key": term(A(V("gap"), "gap_key")),
            "source_investigation_key": term(
                A(V("inv"), "investigation_key")),
            "evidence_sha": term(A(V("gap"), "evidence_sha")),
            "checkpoint_sha256": term(A(V("tr"), "checkpoint_sha256")),
            "trace_sha256": term(A(V("tr"), "trace_sha256")),
            "provenance": "graph_investigation_retention",
            "inverse_action": "withdraw_retained_knowledge",
            "reopen_policy": "new_evidence_digest_only",
        }],
        ["add_edge", "agent", "has_curiosity_retained_knowledge", "know", {}],
        ["add_edge", "know", "retained_from_investigation", "inv", {}],
        ["add_edge", "know", "retained_from_gap", "gap", {}],
        ["add_edge", "know", "retained_from_hypothesis", "hyp", {}],
        ["add_edge", "gap", "produced_retained_knowledge", "know", {}],
    ]
    rules.append({
        "name": "cur_conclude_confirmed_gap",
        "area": "curiosity_conclusion",
        "order": 40,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_hypothesis", "hyp"],
            ["hyp", "about_investigation", "inv"],
            ["hyp", "from_template", "tpl"],
            ["agent", "has_curiosity_experiment", "exp"],
            ["exp", "for_investigation", "inv"],
            ["agent", "has_curiosity_trace_observation", "tr"],
            ["tr", "observed_for_experiment", "exp"],
        ],
        "where": confirmed_where,
        "effects": [
            ["add_node", "conc", CONCLUSION_TYPE, {
                "conclusion_key": term(StringConcat([
                    L("concl:"), A(V("inv"), "investigation_key")])),
                "conclusion_investigation_key": term(
                    A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("gap"), "gap_key")),
                "outcome": "current_worker_gap_confirmed",
                "mechanism_hypothesis_key": term(
                    A(V("hyp"), "hypothesis_key")),
                "provenance": "graph_investigation_judgment",
            }],
            ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
            ["add_edge", "conc", "concluded_investigation", "inv", {}],
            ["add_edge", "conc", "concluded_gap", "gap", {}],
            ["set_attr", "gap", "status", "investigated_gap_confirmed"],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
        ],
        "batch": False,
    })

    # 16b. Retain the supported mechanism + falsified task hypothesis with
    # provenance and applicability shape only once per capability (withdrawn
    # prior knowledge is not duplicated; restoration is an operator control).
    rules.append({
        "name": "cur_retain_confirmed_gap_knowledge",
        "area": "curiosity_conclusion",
        "order": 40,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_hypothesis", "hyp"],
            ["hyp", "about_investigation", "inv"],
            ["hyp", "from_template", "tpl"],
            ["agent", "has_curiosity_experiment", "exp"],
            ["exp", "for_investigation", "inv"],
            ["agent", "has_curiosity_trace_observation", "tr"],
            ["tr", "observed_for_experiment", "exp"],
            ["agent", "has_curiosity_conclusion", "conc"],
            ["conc", "concluded_investigation", "inv"],
            ["conc", "concluded_gap", "gap"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("conc"), "outcome"), L("current_worker_gap_confirmed")),
            Eq(A(V("hyp"), "status"), L("supported")),
            Eq(A(V("tpl"), "template_key"),
               L("mechanism_pending_unconsumed")),
            Eq(A(V("hyp"), "template_key"),
               L("mechanism_pending_unconsumed")),
            Eq(A(V("exp"), "probe_kind"), L(PROBE_TRACE)),
            Eq(A(V("exp"), "status"), L("resolved")),
            Not(Exists(NodesOfType(RETAINED_TYPE), "rk", And(
                Eq(A(V("rk"), "capability_key"),
                   A(V("gap"), "capability_key")),
                Eq(A(V("rk"), "supported_template_key"),
                   L("mechanism_pending_unconsumed")),
            ))),
        ),
        "effects": retained_effects,
        "batch": False,
    })

    # 17. Refute the promoted concern's "still broken" premise when the fresh
    # independent trace outcome is answered correctly.
    rules.append({
        "name": "cur_conclude_worker_answers_correctly",
        "area": "curiosity_conclusion",
        "order": 41,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["agent", "has_curiosity_hypothesis", "hyp"],
            ["hyp", "about_investigation", "inv"],
            ["hyp", "from_template", "tpl"],
            ["agent", "has_curiosity_experiment", "exp"],
            ["exp", "for_investigation", "inv"],
            ["agent", "has_curiosity_trace_observation", "tr"],
            ["tr", "observed_for_experiment", "exp"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("inv", "concluded", 1.0),
            Eq(A(V("hyp"), "status"), L("supported")),
            Eq(A(V("tpl"), "template_key"), L("task_trace_orders_correctly")),
            Eq(A(V("hyp"), "template_key"),
               L("task_trace_orders_correctly")),
            Eq(A(V("exp"), "probe_kind"), L(PROBE_TRACE)),
            Eq(A(V("exp"), "status"), L("resolved")),
            Not(Exists(NodesOfType(CONCLUSION_TYPE), "c", Eq(
                A(V("c"), "conclusion_investigation_key"),
                A(V("inv"), "investigation_key")))),
        ),
        "effects": [
            ["add_node", "conc", CONCLUSION_TYPE, {
                "conclusion_key": term(StringConcat([
                    L("concl:"), A(V("inv"), "investigation_key")])),
                "conclusion_investigation_key": term(
                    A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("gap"), "gap_key")),
                "outcome": "worker_answered_trace_probes_correctly",
                "mechanism_hypothesis_key": term(
                    A(V("hyp"), "hypothesis_key")),
                "provenance": "graph_investigation_judgment",
            }],
            ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
            ["add_edge", "conc", "concluded_investigation", "inv", {}],
            ["add_edge", "conc", "concluded_gap", "gap", {}],
            ["set_attr", "gap", "status", "refuted_current_worker_answers"],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
        ],
        "batch": False,
    })

    # 18. Conclusion when the gap reused retained knowledge on fresh evidence:
    # re-confirm it or supersede it when fresh evidence shows new behavior.
    for suffix, task_status, conclusion_outcome, gap_status, km_effect in (
        ("reconfirmed", "falsified", "retained_prior_confirmed_on_fresh_evidence",
         "investigated_gap_confirmed",
         [["add_edge", "gap", "reconfirmed_retained", "km", {}]]),
        ("superseded", "supported", "retained_prior_superseded_by_fresh_success",
         "refuted_current_worker_answers",
         [["set_attr", "km", "status", "superseded_by_fresh_evidence"]]),
    ):
        rules.append({
            "name": f"cur_conclude_retained_reuse_{suffix}",
            "area": "curiosity_conclusion",
            "order": 42,
            "latency_class": "soft_realtime",
            "match": [
                ["agent", "has_curiosity_policy", "pol"],
                ["agent", "has_curiosity_investigation", "inv"],
                ["inv", "about_gap", "gap"],
                ["gap", "informed_by_retained", "km"],
                ["agent", "has_curiosity_hypothesis", "hyp"],
                ["hyp", "about_investigation", "inv"],
                ["hyp", "from_template", "tpl"],
                ["agent", "has_curiosity_experiment", "exp"],
                ["exp", "for_investigation", "inv"],
            ],
            "where": And(
                policy_on(),
                Eq(A(V("inv"), "status"), L("active")),
                no_attr_flag("inv", "concluded", 1.0),
                Eq(A(V("hyp"), "status"), L(task_status)),
                Eq(A(V("tpl"), "template_key"),
                   L("task_trace_orders_correctly")),
                Eq(A(V("hyp"), "template_key"),
                   L("task_trace_orders_correctly")),
                Eq(A(V("exp"), "probe_kind"), L(PROBE_TRACE)),
                Eq(A(V("exp"), "status"), L("resolved")),
                Not(Exists(NodesOfType(CONCLUSION_TYPE), "c", Eq(
                    A(V("c"), "conclusion_investigation_key"),
                    A(V("inv"), "investigation_key")))),
            ),
            "effects": [
                ["add_node", "conc", CONCLUSION_TYPE, {
                    "conclusion_key": term(StringConcat([
                        L("concl:"), A(V("inv"), "investigation_key")])),
                    "conclusion_investigation_key": term(
                        A(V("inv"), "investigation_key")),
                    "gap_key": term(A(V("gap"), "gap_key")),
                    "outcome": conclusion_outcome,
                    "reused_knowledge_key": term(
                        A(V("km"), "knowledge_key")),
                    "provenance": "graph_investigation_judgment",
                }],
                ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
                ["add_edge", "conc", "concluded_investigation", "inv", {}],
                ["add_edge", "conc", "concluded_gap", "gap", {}],
                ["set_attr", "gap", "status", gap_status],
                ["set_attr", "inv", "status", "complete"],
                ["set_attr", "inv", "concluded", 1.0],
                *km_effect,
            ],
            "batch": False,
        })

    # 19. New external observation with explicit provenance fulfils a pending
    # discriminating request and reopens the gap on that new evidence.
    rules.append({
        "name": "cur_fulfill_request_from_external_observation",
        "area": "curiosity_reopen",
        "order": 50,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_observation_request", "req"],
            ["agent", "has_curiosity_external_observation", "ob"],
            ["ob", "responds_to_request", "req"],
            ["agent", "has_curiosity_gap", "gap"],
            ["gap", "requests_observation", "req"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("gap"), "status"), L("awaiting_observation")),
            Eq(A(V("inv"), "status"), L("awaiting_observation")),
            Eq(A(V("ob"), "provenance_verified"), L(1.0)),
            Eq(A(V("ob"), "request_key"), A(V("req"), "request_key")),
            Not(Exists(NodesOfType(WITNESS_TYPE), "w", Eq(
                A(V("w"), "external_observation_key"),
                A(V("ob"), "observation_key")))),
        ),
        "effects": [
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_by_observation_key",
             term(A(V("ob"), "observation_key"))],
            ["set_attr", "gap", "status", "open"],
            ["set_attr", "gap", "reopened", 1.0],
            ["set_attr", "gap", "reopen_observation_key",
             term(A(V("ob"), "observation_key"))],
            ["set_attr", "inv", "status", "reopened_observation_available"],
            ["add_node", "wit", WITNESS_TYPE, {
                "witness_key": term(StringConcat([
                    L("wit:"), A(V("ob"), "observation_key")])),
                "external_observation_key": term(
                    A(V("ob"), "observation_key")),
                "request_key": term(A(V("req"), "request_key")),
                "gap_key": term(A(V("gap"), "gap_key")),
                "status": "fulfilled",
                "kind": "external_observation_witness",
                "observed_kind": term(A(V("ob"), "observed_kind")),
                "provenance": "external_producer_observation",
            }],
            ["add_edge", "agent", "has_curiosity_witness", "wit", {}],
            ["add_edge", "gap", "reopened_by_observation", "ob", {}],
        ],
        "batch": False,
    })

    # 19b. A gap reopened by a new explicit-provenance observation is reviewed
    # in one bounded step and closed with that evidence witness (no spin).
    rules.append({
        "name": "cur_conclude_reopened_observation_review",
        "area": "curiosity_conclusion",
        "order": 43,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_investigation", "inv"],
            ["inv", "about_gap", "gap"],
            ["gap", "reopened_by_observation", "ob"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("inv"), "status"), L("active")),
            no_attr_flag("inv", "concluded", 1.0),
            Eq(A(V("gap"), "reopened"), L(1.0)),
            Eq(A(V("gap"), "reopen_observation_key"),
               A(V("ob"), "observation_key")),
            Not(Exists(NodesOfType(CONCLUSION_TYPE), "c", Eq(
                A(V("c"), "conclusion_investigation_key"),
                A(V("inv"), "investigation_key")))),
        ),
        "effects": [
            ["add_node", "conc", CONCLUSION_TYPE, {
                "conclusion_key": term(StringConcat([
                    L("concl:"), A(V("inv"), "investigation_key")])),
                "conclusion_investigation_key": term(
                    A(V("inv"), "investigation_key")),
                "gap_key": term(A(V("gap"), "gap_key")),
                "outcome": "new_evidence_observation_recorded",
                "external_observation_key": term(
                    A(V("ob"), "observation_key")),
                "observed_kind": term(A(V("ob"), "observed_kind")),
                "provenance": "graph_investigation_judgment",
            }],
            ["add_edge", "agent", "has_curiosity_conclusion", "conc", {}],
            ["add_edge", "conc", "concluded_investigation", "inv", {}],
            ["add_edge", "conc", "concluded_gap", "gap", {}],
            ["set_attr", "gap", "status", "investigated_with_new_observation"],
            ["set_attr", "inv", "status", "complete"],
            ["set_attr", "inv", "concluded", 1.0],
        ],
        "batch": False,
    })

    # 19c. Finish the bounded run once its single investigation concluded.
    rules.append({
        "name": "cur_complete_run",
        "area": "curiosity_conclusion",
        "order": 44,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_curiosity_policy", "pol"],
            ["agent", "has_curiosity_run", "run"],
            ["agent", "has_curiosity_investigation", "inv"],
        ],
        "where": And(
            policy_on(),
            Eq(A(V("run"), "status"), L("selected")),
            Eq(A(V("inv"), "run_key"), A(V("run"), "run_key")),
            Eq(A(V("inv"), "status"), L("complete")),
        ),
        "effects": [
            ["set_attr", "run", "status", "complete"],
        ],
        "batch": False,
    })

    # 20. Operator withdrawal / restoration of retained knowledge (the control
    # is a graph event; a Python CLI only projects the event bytes).
    for action, status in (("withdraw", "withdrawn"), ("restore", "retained")):
        rules.append({
            "name": f"cur_apply_control_{action}",
            "area": "curiosity_control",
            "order": 55,
            "latency_class": "soft_realtime",
            "match": [
                ["agent", "has_curiosity_policy", "pol"],
                ["agent", "has_curiosity_control_event", "ctrl"],
                ["agent", "has_curiosity_retained_knowledge", "km"],
            ],
            "where": And(
                policy_on(),
                Eq(A(V("ctrl"), "status"), L("pending")),
                Eq(A(V("ctrl"), "action"), L(action)),
                Eq(A(V("ctrl"), "knowledge_key"),
                   A(V("km"), "knowledge_key")),
                Eq(A(V("km"), "status"),
                   L("retained" if action == "withdraw"
                     else "withdrawn")),
            ),
            "effects": [
                ["set_attr", "km", "status", status],
                ["set_attr", "ctrl", "status", "applied"],
                ["add_edge", "ctrl", "controlled_knowledge", "km", {}],
            ],
            "batch": False,
        })

    # Nodes: policy + hypothesis templates.
    nodes = [{
        "local_id": 1,
        "type": POLICY_TYPE,
        "attrs": {
            "name": "autonomous_curiosity_investigation_v1",
            "enabled": 1.0,
            "observe": 1.0,
            "roster": "historical_backlog_investigation",
        },
    }]
    templates = [
        ("mechanism_extraction_absent", "mechanism",
         "no_typed_observation_extracted"),
        ("mechanism_pending_unconsumed", "mechanism",
         "typed_observation_pending_without_adopted_consumer"),
        ("task_trace_orders_correctly", "task",
         "fresh_trace_order_answered_correctly"),
        ("task_trace_surface_order", "task",
         "fresh_trace_answer_follows_surface_order"),
    ]
    for offset, (key, kind, prediction) in enumerate(templates, start=2):
        nodes.append({
            "local_id": offset,
            "type": TEMPLATE_TYPE,
            "attrs": {
                "template_key": key,
                "hypothesis_kind": kind,
                "prediction_kind": prediction,
                "status": "active",
            },
        })
    edges = [
        {"src": {"role": "agent_root"}, "type": "has_curiosity_policy",
         "tgt": {"local": 1}, "attrs": {}},
    ]
    for offset in range(2, 2 + len(templates)):
        edges.append({
            "src": {"role": "agent_root"},
            "type": "has_curiosity_template",
            "tgt": {"local": offset},
            "attrs": {},
        })

    edge_specs = [
        ("Agent", "has_curiosity_policy", POLICY_TYPE),
        ("Agent", "has_curiosity_template", TEMPLATE_TYPE),
        ("Agent", "has_curiosity_backlog_snapshot", SNAPSHOT_TYPE),
        ("Agent", "has_curiosity_evidence", EVIDENCE_TYPE),
        ("Agent", "has_curiosity_run", RUN_TYPE),
        ("Agent", "has_curiosity_gap", GAP_TYPE),
        ("Agent", "has_curiosity_investigation", INVESTIGATION_TYPE),
        ("Agent", "has_curiosity_hypothesis", HYPOTHESIS_TYPE),
        ("Agent", "has_curiosity_experiment", EXPERIMENT_TYPE),
        ("Agent", "has_curiosity_observation", OBSERVATION_TYPE),
        ("Agent", "has_curiosity_trace_observation", TRACE_TYPE),
        ("Agent", "has_curiosity_probe_observation", PROBE_TYPE),
        ("Agent", "has_curiosity_witness", WITNESS_TYPE),
        ("Agent", "has_curiosity_conclusion", CONCLUSION_TYPE),
        ("Agent", "has_curiosity_retained_knowledge", RETAINED_TYPE),
        ("Agent", "has_curiosity_observation_request", REQUEST_TYPE),
        ("Agent", "has_curiosity_external_observation", EXTERNAL_OBS_TYPE),
        ("Agent", "has_curiosity_control_event", CONTROL_TYPE),
        (EVIDENCE_TYPE, "observed_in_snapshot", SNAPSHOT_TYPE),
        (GAP_TYPE, "about_evidence", EVIDENCE_TYPE),
        (GAP_TYPE, "informed_by_retained", RETAINED_TYPE),
        (GAP_TYPE, "requests_observation", REQUEST_TYPE),
        (GAP_TYPE, "produced_retained_knowledge", RETAINED_TYPE),
        (GAP_TYPE, "reconfirmed_retained", RETAINED_TYPE),
        (GAP_TYPE, "reopened_by_observation", EXTERNAL_OBS_TYPE),
        (INVESTIGATION_TYPE, "about_gap", GAP_TYPE),
        (INVESTIGATION_TYPE, "uses_retained_knowledge", RETAINED_TYPE),
        (RUN_TYPE, "selects_gap", GAP_TYPE),
        (HYPOTHESIS_TYPE, "about_investigation", INVESTIGATION_TYPE),
        (HYPOTHESIS_TYPE, "from_template", TEMPLATE_TYPE),
        (HYPOTHESIS_TYPE, "has_curiosity_witness", WITNESS_TYPE),
        (EXPERIMENT_TYPE, "for_investigation", INVESTIGATION_TYPE),
        (EXPERIMENT_TYPE, "tests_gap", GAP_TYPE),
        (EXPERIMENT_TYPE, "uses_retained_knowledge", RETAINED_TYPE),
        (OBSERVATION_TYPE, "observed_for_experiment", EXPERIMENT_TYPE),
        (OBSERVATION_TYPE, "observed_for_investigation", INVESTIGATION_TYPE),
        (TRACE_TYPE, "observed_for_experiment", EXPERIMENT_TYPE),
        (PROBE_TYPE, "part_of_experiment", EXPERIMENT_TYPE),
        (PROBE_TYPE, "tests_trace", TRACE_TYPE),
        (RETAINED_TYPE, "retained_from_investigation", INVESTIGATION_TYPE),
        (RETAINED_TYPE, "retained_from_gap", GAP_TYPE),
        (RETAINED_TYPE, "retained_from_hypothesis", HYPOTHESIS_TYPE),
        (CONCLUSION_TYPE, "concluded_investigation", INVESTIGATION_TYPE),
        (CONCLUSION_TYPE, "concluded_gap", GAP_TYPE),
        (EXTERNAL_OBS_TYPE, "responds_to_request", REQUEST_TYPE),
        (CONTROL_TYPE, "controlled_knowledge", RETAINED_TYPE),
    ]
    productions = []
    for index, (src, edge_type, tgt) in enumerate(edge_specs):
        productions.append({
            "provenance": f"autonomous_curiosity_investigation:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge_type,
            "tgt": {"type": tgt, "var": "t"},
        })

    return {
        "id": "autonomous_curiosity_investigation",
        "version": "1.0.0",
        "depends_on": [],
        "area": "autonomous_curiosity",
        "description": (
            "Autonomous historical-concern curiosity: eligible backlog gaps "
            "are selected one per bounded run; competing mechanism and "
            "independent trace-task hypotheses are formed, probed on "
            "disposable worker checkpoint forks, judged with native terms, "
            "and retained or deferred with provenance, observation requests "
            "and new-evidence-only reopening."),
        "microtheory": {
            "name": "autonomous_curiosity_investigation",
            "description": (
                "Unresolved historical human concerns are investigated "
                "without a teacher: one supported gap per bounded run, "
                "competing structural hypotheses, independent executed-trace "
                "outcomes, retention/falsification with provenance and "
                "bounded requests for missing evidence."),
        },
        "nodes": nodes,
        "edges": edges,
        "productions": productions,
        "rules": rules,
    }


def main() -> None:
    output = ROOT / "seeds/autonomous_curiosity_investigation.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
