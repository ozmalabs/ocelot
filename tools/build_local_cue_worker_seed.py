#!/usr/bin/env python3
"""Authoring helper emitting seeds/local_cue_worker_control.json.

Graph data only — no agent runs and no expected answers, validation labels or
lexical role lists live here. The emitted seed adds worker-control rules to
the local cue-category learner:

* gap pursuit: an open LocalCueGap asks for the smallest discriminating
  independent outcome observation (actor + claim + cue) when no adopted
  cue-category binding covers the source cue;
* observation-request lifecycle: the request is fulfilled by one independent
  observed outcome or marked conflicting when independent outcomes disagree;
* independent replay request: a staged cue-category lesson with a frozen
  proposal requests independent replay on a disposable checkpoint fork;
* replay request resolution (adopted or rejected after the witness/replay
  verdict) with pending-recovery rules that re-derive a missing request when
  the graph holds a staged lesson without one;
* conflict rejection: conflicting independent outcomes mint an explicit
  rejected evidence node once and mark the related observation request.

The host worker only carries I/O, lease/commit, validation world adapter and
checkpoint forks; no Python code selects a lesson, proposal, request or role.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OPERATION = "bind_attribution_cue_category"
ROLE_OPERATION = "bind_attribution_source_role_by_cue_scope_shape"
POLICY_TYPE = "LocalCueCategoryPolicy"
STATEMENT_TYPE = "LocalCueStatement"
SOURCE_TYPE = "LocalCueSource"
OBSERVED_TYPE = "LocalCueObservedRole"
OBS_GAP_TYPE = "LocalCueGap"
OBS_REQ_TYPE = "LocalCueObservationRequest"
REPLAY_REQ_TYPE = "LocalReplayRequest"
REJECTION_TYPE = "LocalCueEvidenceRejection"
EVALUATOR_ID = "local_cue_category_binding_replay.v1"


def V(name):
    return {"type": "Var", "name": name}


def L(value):
    return {"type": "Lit", "value": value}


def A(node, key):
    return {"type": "Attr", "node": node, "key": key}


def Eq(a, b):
    return {"type": "Eq", "a": a, "b": b}


def And(*items):
    return {"type": "And", "items": list(items)}


def Or(*items):
    return {"type": "Or", "items": list(items)}


def Not(arg):
    return {"type": "Not", "arg": arg}


def Gt(a, b):
    return {"type": "Gt", "a": a, "b": b}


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


def ToJsonString(value):
    return {"type": "ToJsonString", "value": value}


def MkDict(pairs):
    return {"type": "MkDict", "items": pairs}


def Vec(items):
    return {"type": "Vec", "items": items}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def term(value):
    return {"__term__": value}


def policy_observe():
    return Eq(A(V("pol"), "observe"), L(1.0))


def policy_enabled():
    return Eq(A(V("pol"), "enabled"), L(1.0))


def source_matches_observed(var, src):
    return And(
        Eq(A(V(var), "status"), L("observed")),
        Eq(A(V(var), "session_id"), A(V(src), "session_id")),
        Eq(A(V(var), "source_surface_lower"), A(V(src), "surface_lower")),
        Eq(A(V(var), "cue_surface_lower"), A(V(src), "cue_surface_lower")),
        Eq(A(V(var), "claim_content_lower"),
           A(V(src), "claim_content_lower")),
        Eq(A(V(var), "source_rank"), A(V(src), "source_rank")),
        Eq(A(V(var), "scope_depth"), A(V(src), "scope_depth")),
    )


def observation_request_key(gap, src):
    return ToJsonString(MkDict([
        L("session_id"), A(V(gap), "session_id"),
        L("surface_lower"), A(V(src), "surface_lower"),
        L("cue_surface_lower"), A(V(src), "cue_surface_lower"),
        L("claim_content_lower"), A(V(src), "claim_content_lower"),
        L("source_rank"), A(V(src), "source_rank"),
        L("scope_depth"), A(V(src), "scope_depth"),
    ]))



def build():
    rules = []

    # 1. Graph gap pursuit: mint one discriminating observation request per
    # open gap when no adopted binding covers its source cue.
    request_key = observation_request_key("gap", "src")
    rules.append({
        "name": "lcw_request_observation_for_gap",
        "area": "cue_worker_control",
        "order": 20,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_gap", "gap"],
            ["gap", "about_source", "src"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("gap"), "status"), L("open")),
            Not(Eq(A(V("gap"), "pursuit_status"), L("observation_requested"))),
            Not(Eq(A(V("gap"), "pursuit_status"),
                   L("observation_observed"))),
            Not(Eq(A(V("gap"), "pursuit_status"),
                   L("conflicting_observations"))),
            Not(Exists(
                NodesOfType("LearnedInstructionConstruction"), "bound", And(
                    Eq(A(V("bound"), "status"), L("adopted")),
                    Or(Eq(A(V("bound"), "operation"), L(OPERATION)),
                       Eq(A(V("bound"), "operation"), L(ROLE_OPERATION))),
                    Eq(A(V("bound"), "binding_cue_surface"),
                       A(V("src"), "cue_surface_lower")),
                ))),
            Not(Exists(NodesOfType(OBS_REQ_TYPE), "prior_req", And(
                Eq(A(V("prior_req"), "session_id"),
                   A(V("gap"), "session_id")),
                Eq(A(V("prior_req"), "surface_lower"),
                   A(V("src"), "surface_lower")),
                Eq(A(V("prior_req"), "cue_surface_lower"),
                   A(V("src"), "cue_surface_lower")),
                Eq(A(V("prior_req"), "claim_content_lower"),
                   A(V("src"), "claim_content_lower")),
                Eq(A(V("prior_req"), "source_rank"),
                   A(V("src"), "source_rank")),
                Eq(A(V("prior_req"), "scope_depth"),
                   A(V("src"), "scope_depth")),
            ))),
        ),
        "effects": [
            ["add_node", "req", OBS_REQ_TYPE, {
                "request_key": term(request_key),
                "session_id": term(A(V("gap"), "session_id")),
                "message_id": term(A(V("gap"), "message_id")),
                "surface": term(A(V("src"), "surface")),
                "surface_lower": term(A(V("src"), "surface_lower")),
                "source_rank": term(A(V("src"), "source_rank")),
                "scope_depth": term(A(V("src"), "scope_depth")),
                "cue_surface": term(A(V("src"), "cue_surface")),
                "cue_surface_lower": term(
                    A(V("src"), "cue_surface_lower")),
                "claim_content_lower": term(
                    A(V("src"), "claim_content_lower")),
                "requested_observation":
                    "independent_outcome_for_actor_claim",
                "discriminating_dimension": "outcome_kind_for_source_cue",
                "candidate_role_count": term(
                    Count(NodesOfType("CueRoleCategory"))),
                "status": "pending",
                "provenance": "graph_gap_pursuit_observation_request",
            }],
            ["add_edge", "agent", "has_local_cue_observation_request",
             "req", {}],
            ["add_edge", "req", "requested_from_gap", "gap", {}],
            ["add_edge", "req", "observation_request_for_source", "src", {}],
            ["set_attr", "gap", "pursuit_status", "observation_requested"],
            ["set_attr", "gap", "observation_request_key", term(request_key)],
        ],
        "batch": False,
    })

    # 2. Conflicting independent outcomes for the same cue surface (the
    # existing proposal rule already refuses to propose under any such
    # conflict; this records the rejected evidence once per cue).
    rules.append({
        "name": "lcw_record_conflicting_outcome_rejection",
        "area": "cue_worker_control",
        "order": 21,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_observed_role", "oa"],
            ["agent", "has_local_cue_observed_role", "ob"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("oa"), "status"), L("observed")),
            Eq(A(V("ob"), "status"), L("observed")),
            Eq(A(V("oa"), "cue_surface_lower"),
               A(V("ob"), "cue_surface_lower")),
            Not(Eq(A(V("oa"), "relation_role"),
                   A(V("ob"), "relation_role"))),
            Not(Eq(A(V("oa"), "event_id"), A(V("ob"), "event_id"))),
            Gt(A(V("oa"), "message_id"), A(V("ob"), "message_id")),
            Not(Exists(NodesOfType(REJECTION_TYPE), "prior_rej", And(
                Eq(A(V("prior_rej"), "reason"),
                   L("conflicting_independent_outcomes")),
                Eq(A(V("prior_rej"), "cue_surface_lower"),
                   A(V("oa"), "cue_surface_lower")),
            ))),
        ),
        "effects": [
            ["add_node", "rej", REJECTION_TYPE, {
                "session_id": term(A(V("oa"), "session_id")),
                "cue_surface": term(A(V("oa"), "cue_surface_lower")),
                "cue_surface_lower": term(
                    A(V("oa"), "cue_surface_lower")),
                "surface_lower": term(
                    A(V("oa"), "source_surface_lower")),
                "claim_content_lower": term(
                    A(V("oa"), "claim_content_lower")),
                "reason": "conflicting_independent_outcomes",
                "status": "rejected",
                "provenance": "graph_independent_outcome_conflict",
                "conflicting_role_a": term(
                    A(V("oa"), "relation_role")),
                "conflicting_role_b": term(
                    A(V("ob"), "relation_role")),
            }],
            ["add_edge", "agent", "has_local_cue_rejection", "rej", {}],
        ],
        "batch": False,
    })

    # 2b. Mark pending observation requests for that cue conflicting, once.
    rules.append({
        "name": "lcw_mark_observation_request_conflicting",
        "area": "cue_worker_control",
        "order": 22,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_observation_request", "req"],
            ["agent", "has_local_cue_rejection", "rej"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("rej"), "reason"),
               L("conflicting_independent_outcomes")),
            Eq(A(V("rej"), "cue_surface_lower"),
               A(V("req"), "cue_surface_lower")),
        ),
        "effects": [
            ["set_attr", "req", "status", "conflicting_evidence"],
            ["set_attr", "req", "resolution_reason",
             "conflicting_independent_outcomes"],
            ["add_edge", "req", "request_conflict_reported_by", "rej", {}],
        ],
        "batch": False,
    })

    # 3. Fulfill one pending observation request with the unique independent
    # observed outcome matching its exact cue/source/claim occurrence.
    match_obs = And(
        Eq(A(V("obs"), "session_id"), A(V("src"), "session_id")),
        Eq(A(V("obs"), "source_surface_lower"), A(V("src"), "surface_lower")),
        Eq(A(V("obs"), "cue_surface_lower"),
           A(V("src"), "cue_surface_lower")),
        Eq(A(V("obs"), "claim_content_lower"),
           A(V("src"), "claim_content_lower")),
        Eq(A(V("obs"), "source_rank"), A(V("src"), "source_rank")),
        Eq(A(V("obs"), "scope_depth"), A(V("src"), "scope_depth")),
    )
    rules.append({
        "name": "lcw_fulfill_observation_request",
        "area": "cue_worker_control",
        "order": 22,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["agent", "has_local_cue_observation_request", "req"],
            ["req", "observation_request_for_source", "src"],
            ["req", "requested_from_gap", "gap"],
            ["agent", "has_local_cue_observed_role", "obs"],
            ["agent", "has_cue_role_category", "role"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("obs"), "status"), L("observed")),
            match_obs,
            Eq(A(V("obs"), "outcome_kind"),
               A(V("role"), "outcome_kind")),
            Eq(A(V("obs"), "relation_role"),
               A(V("role"), "relation_role")),
            Eq(Count(Filter(
                NodesOfType(OBSERVED_TYPE), "o2", And(
                    Eq(A(V("o2"), "status"), L("observed")),
                    Eq(A(V("o2"), "session_id"),
                       A(V("obs"), "session_id")),
                    Eq(A(V("o2"), "source_surface_lower"),
                       A(V("obs"), "source_surface_lower")),
                    Eq(A(V("o2"), "cue_surface_lower"),
                       A(V("obs"), "cue_surface_lower")),
                    Eq(A(V("o2"), "claim_content_lower"),
                       A(V("obs"), "claim_content_lower")),
                    Eq(A(V("o2"), "source_rank"),
                       A(V("obs"), "source_rank")),
                    Eq(A(V("o2"), "scope_depth"),
                       A(V("obs"), "scope_depth")),
                ))), L(1)),
            Not(Exists(NodesOfType(REJECTION_TYPE), "prior_rej", And(
                Eq(A(V("prior_rej"), "request_key"),
                   A(V("req"), "request_key")),
            ))),
        ),
        "effects": [
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "outcome_kind",
             term(A(V("obs"), "outcome_kind"))],
            ["set_attr", "req", "fulfilled_relation_role",
             term(A(V("role"), "relation_role"))],
            ["set_attr", "req", "fulfilled_source_surface",
             term(A(V("obs"), "source_surface"))],
            ["set_attr", "req", "fulfilled_event_id",
             term(A(V("obs"), "event_id"))],
            ["add_edge", "req", "fulfilled_by_observation", "obs", {}],
            ["set_attr", "gap", "pursuit_status", "observation_observed"],
        ],
        "batch": False,
    })

    # 4. Independent replay request: one per staged cue-category lesson with a
    # frozen proposal, derived from graph state, never selected by Python.
    rules.append({
        "name": "lcw_request_replay_for_staged_lesson",
        "area": "cue_worker_control",
        "order": 24,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["lesson", "tests_construction_proposal", "proposal"],
        ],
        "where": And(
            policy_enabled(),
            Eq(A(V("lesson"), "lesson_kind"),
               L("local_cue_category_binding")),
            Eq(A(V("lesson"), "status"), L("staged")),
            Eq(A(V("proposal"), "status"), L("frozen_for_replay")),
            Not(Exists(NodesOfType(REPLAY_REQ_TYPE), "prior_req", And(
                Eq(A(V("prior_req"), "lesson_key"),
                   A(V("lesson"), "lesson_key")),
            ))),
        ),
        "effects": [
            ["add_node", "req", REPLAY_REQ_TYPE, {
                "request_key": term(A(V("lesson"), "lesson_key")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
                "binding_cue_surface":
                    term(A(V("proposal"), "binding_cue_surface")),
                "relation_role": term(A(V("proposal"), "relation_role")),
                "evaluator_id": EVALUATOR_ID,
                "status": "pending_replay",
                "provenance": "graph_replay_request",
            }],
            ["add_edge", "agent", "has_local_replay_request", "req", {}],
            ["add_edge", "req", "requests_replay_for", "lesson", {}],
            ["add_edge", "req", "replay_candidate", "proposal", {}],
            ["set_attr", "lesson", "replay_requested", 1.0],
            ["set_attr", "proposal", "replay_requested", 1.0],
        ],
        "batch": False,
    })

    # 5. Resolve a pending replay request from the graph's own replay verdict.
    # A witness already present after a crash is consumed by the existing
    # pass/fail rules first, then this rule closes the pending request.
    resolve_match = [
        ["agent", "has_local_cue_policy", "pol"],
        ["agent", "has_local_replay_request", "req"],
        ["req", "requests_replay_for", "lesson"],
        ["req", "replay_candidate", "proposal"],
        ["lesson", "validated_by", "replay"],
        ["lesson", "has_construction_witness", "witness"],
    ]
    rules.append({
        "name": "lcw_resolve_replay_request_passed",
        "area": "cue_worker_control",
        "order": 25,
        "latency_class": "soft_realtime",
        "match": resolve_match,
        "where": And(
            policy_enabled(),
            Eq(A(V("req"), "status"), L("pending_replay")),
            Or(Eq(A(V("lesson"), "status"), L("replayed_passed")),
               Eq(A(V("lesson"), "status"), L("adopted"))),
            Or(Eq(A(V("proposal"), "status"), L("replayed_passed")),
               Eq(A(V("proposal"), "status"), L("adopted"))),
            Eq(A(V("replay"), "outcome"), L("passed")),
        ),
        "effects": [
            ["set_attr", "req", "status", "resolved_passed"],
            ["set_attr", "req", "resolution_outcome", "passed"],
            ["add_edge", "req", "resolved_by_replay", "replay", {}],
            ["add_edge", "req", "resolved_by_witness", "witness", {}],
            ["set_attr", "lesson", "replay_request_status",
             "resolved_passed"],
        ],
        "batch": False,
    })
    rules.append({
        "name": "lcw_resolve_replay_request_rejected",
        "area": "cue_worker_control",
        "order": 25,
        "latency_class": "soft_realtime",
        "match": resolve_match,
        "where": And(
            policy_enabled(),
            Eq(A(V("req"), "status"), L("pending_replay")),
            Eq(A(V("lesson"), "status"), L("blocked")),
            Eq(A(V("replay"), "outcome"), L("failed")),
        ),
        "effects": [
            ["set_attr", "req", "status", "resolved_rejected"],
            ["set_attr", "req", "resolution_outcome", "failed"],
            ["add_edge", "req", "resolved_by_replay", "replay", {}],
            ["add_edge", "req", "resolved_by_witness", "witness", {}],
            ["set_attr", "lesson", "replay_request_status",
             "resolved_rejected"],
        ],
        "batch": False,
    })

    # 6. Pending recovery: a staged lesson whose request was lost/never
    # committed gets a fresh pending request; an already replayed lesson is
    # not requested again (the guard above keys on lesson_key across statuses).
    # This rule makes the request re-derivable from graph state alone when a
    # checkpoint has a staged lesson but no request node.
    rules.append({
        "name": "lcw_recover_missing_replay_request",
        "area": "cue_worker_control",
        "order": 26,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_cue_policy", "pol"],
            ["lesson", "tests_construction_proposal", "proposal"],
            ["lesson", "has_construction_witness", "witness"],
        ],
        "where": And(
            policy_enabled(),
            Eq(A(V("lesson"), "lesson_kind"),
               L("local_cue_category_binding")),
            Or(Eq(A(V("lesson"), "status"), L("replayed_passed")),
               Eq(A(V("lesson"), "status"), L("blocked")),
               Eq(A(V("lesson"), "status"), L("adopted"))),
            Not(Exists(NodesOfType(REPLAY_REQ_TYPE), "prior_req", And(
                Eq(A(V("prior_req"), "lesson_key"),
                   A(V("lesson"), "lesson_key")),
            ))),
        ),
        "effects": [
            ["add_node", "req", REPLAY_REQ_TYPE, {
                "request_key": term(A(V("lesson"), "lesson_key")),
                "lesson_key": term(A(V("lesson"), "lesson_key")),
                "binding_cue_surface":
                    term(A(V("proposal"), "binding_cue_surface")),
                "relation_role": term(A(V("proposal"), "relation_role")),
                "evaluator_id": EVALUATOR_ID,
                "status": "recovered_resolved",
                "resolution_outcome": term(A(V("lesson"), "status")),
                "provenance": "graph_pending_recovery",
            }],
            ["add_edge", "agent", "has_local_replay_request", "req", {}],
            ["add_edge", "req", "requests_replay_for", "lesson", {}],
            ["add_edge", "req", "replay_candidate", "proposal", {}],
            ["set_attr", "lesson", "replay_request_status",
             "recovered_resolved"],
        ],
        "batch": False,
    })

    nodes = []
    productions = [
        {"src": {"type": "Agent", "var": "src"},
         "edge_type": "has_local_cue_observation_request",
         "tgt": {"type": OBS_REQ_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": OBS_REQ_TYPE, "var": "src"},
         "edge_type": "requested_from_gap",
         "tgt": {"type": OBS_GAP_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": OBS_REQ_TYPE, "var": "src"},
         "edge_type": "observation_request_for_source",
         "tgt": {"type": SOURCE_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": OBS_REQ_TYPE, "var": "src"},
         "edge_type": "fulfilled_by_observation",
         "tgt": {"type": OBSERVED_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": "Agent", "var": "src"},
         "edge_type": "has_local_cue_rejection",
         "tgt": {"type": REJECTION_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": OBS_REQ_TYPE, "var": "src"},
         "edge_type": "request_conflict_reported_by",
         "tgt": {"type": REJECTION_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": "Agent", "var": "src"},
         "edge_type": "has_local_replay_request",
         "tgt": {"type": REPLAY_REQ_TYPE, "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": REPLAY_REQ_TYPE, "var": "src"},
         "edge_type": "requests_replay_for",
         "tgt": {"type": "LessonCandidate", "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": REPLAY_REQ_TYPE, "var": "src"},
         "edge_type": "replay_candidate",
         "tgt": {"type": "LocalCueCategoryProposal", "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": REPLAY_REQ_TYPE, "var": "src"},
         "edge_type": "resolved_by_replay",
         "tgt": {"type": "LessonReplay", "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
        {"src": {"type": REPLAY_REQ_TYPE, "var": "src"},
         "edge_type": "resolved_by_witness",
         "tgt": {"type": "IndependentConstructionReplayWitness", "var": "tgt"},
         "provenance": "local_cue_worker_control:production"},
    ]
    manifest = {
        "id": "local_cue_worker_control",
        "version": "1.0.0",
        "depends_on": ["local_cue_category_learning"],
        "area": "cue_worker_control",
        "description": (
            "Graph-owned unattended worker control for the local cue-category "
            "learner: open-gap discriminating observation requests, outcome "
            "fulfillment and explicit conflict rejection, one independent "
            "replay request per staged frozen lesson, replay verdict "
            "resolution and pending-request recovery. No labels, teacher "
            "requests or Python selections live here."),
        "microtheory": {
            "name": "local_cue_worker_control",
            "description": (
                "Unattended local improvement pursues an open cue-category gap "
                "by requesting the smallest discriminating outcome observation, "
                "requests independent replay for staged candidates and "
                "rejects conflicting evidence."),
        },
        "nodes": nodes,
        "rules": rules,
        "productions": productions,
    }
    return manifest



def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        ROOT / "seeds/local_cue_worker_control.json")
    manifest = build()
    out.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")


if __name__ == "__main__":
    main()
