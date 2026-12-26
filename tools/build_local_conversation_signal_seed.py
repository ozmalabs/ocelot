#!/usr/bin/env python3
"""Authoring helper emitting seeds/local_conversation_signal_learning.json.

Graph data only: no agent runs and no expected answers, lexical role lists or
outcome labels live here.  The emitted seed adds graph-native rules for:

* minting a prediction from a mechanically projected conversation observation;
* turning an explicit structured correction into a prediction residual (or,
  when it cannot be linked to a prediction, an unresolved concern);
* turning structured unresolved-concern snapshots into active concern nodes and
  retiring them when the source reports resolution/retirement;
* deriving failed predictions / unresolved concerns into graph-issued
  discriminating local observation requests (bounded outbox);
* recording independent observable outcomes, confirming predictions on an
  explicit match, minting mismatch residuals, and fulfilling requests only on
  exact explicit target linkage (unknowns remain pending);
* semantic-key dedup and duplicate/resolved concern retirement.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

POLICY_TYPE = "LocalSignalLearningPolicy"
OBSERVATION_TYPE = "LocalConversationObservation"
PREDICTION_TYPE = "LocalPrediction"
CORRECTION_TYPE = "LocalCorrectionObservation"
CONCERN_OBSERVATION_TYPE = "LocalConcernObservation"
INDEPENDENT_OUTCOME_TYPE = "LocalIndependentOutcome"
RESIDUAL_TYPE = "LocalPredictionResidual"
CONCERN_TYPE = "LocalConcern"
REQUEST_TYPE = "LocalDiscriminatingObservationRequest"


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


def Argmin(source, var_name, value):
    return {"type": "Argmin", "source": source, "var_name": var_name,
            "value": value}


def ToJsonString(value):
    return {"type": "ToJsonString", "value": value}


def MkDict(pairs):
    return {"type": "MkDict", "items": pairs}


def StringConcat(parts):
    return {"type": "StringConcat", "parts": parts}


def term(value):
    return {"__term__": value}


def policy_observe():
    return Eq(A(V("pol"), "observe"), L(1.0))


def source_status_resolved(var):
    return Or(
        Eq(A(V(var), "source_status"), L("resolved")),
        Eq(A(V(var), "source_status"), L("retired")),
        Eq(A(V(var), "source_status"), L("processed")),
        Eq(A(V(var), "source_status"), L("closed")),
        Eq(A(V(var), "source_status"), L("done")),
        Eq(A(V(var), "source_status"), L("dismissed")),
    )


def source_status_unresolved(var):
    return And(
        Not(Eq(A(V(var), "source_status"), L("resolved"))),
        Not(Eq(A(V(var), "source_status"), L("retired"))),
        Not(Eq(A(V(var), "source_status"), L("processed"))),
        Not(Eq(A(V(var), "source_status"), L("closed"))),
        Not(Eq(A(V(var), "source_status"), L("done"))),
        Not(Eq(A(V(var), "source_status"), L("dismissed"))),
    )


def target_match_outcome_prediction(out_var, pred_var):
    return Or(
        Eq(A(V(out_var), "target_prediction_key"),
           A(V(pred_var), "prediction_key")),
        Eq(A(V(out_var), "target_source_id"),
           A(V(pred_var), "source_id")),
    )


def outcome_matches_prediction_nonempty(out_var, pred_var):
    return And(
        Not(Eq(A(V(out_var), "observed_value"), L(""))),
        Eq(A(V(out_var), "observed_value"),
           A(V(pred_var), "predicted_value")),
    )


def outcome_mismatches_prediction_nonempty(out_var, pred_var):
    return And(
        Not(Eq(A(V(out_var), "observed_value"), L(""))),
        Not(Eq(A(V(out_var), "observed_value"),
               A(V(pred_var), "predicted_value"))),
    )


def build():
    rules = []

    # 1. Record the graph's own released response as an unverified prediction.
    rules.append({
        "name": "lsc_mint_prediction_for_observation",
        "area": "local_signal_learning",
        "order": 10,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_conversation_observation", "obs"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("obs"), "status"), L("observed")),
            Not(Eq(A(V("obs"), "prediction_status"),
                   L("prediction_recorded"))),
            Not(Exists(NodesOfType(PREDICTION_TYPE), "prior", And(
                Eq(A(V("prior"), "prediction_key"),
                   A(V("obs"), "source_id")),
            ))),
        ),
        "effects": [
            ["add_node", "pred", PREDICTION_TYPE, {
                "prediction_key": term(A(V("obs"), "source_id")),
                "source_id": term(A(V("obs"), "source_id")),
                "session_id": term(A(V("obs"), "session_id")),
                "message_id": term(A(V("obs"), "message_id")),
                "predicted_value": term(A(V("obs"), "predicted_value")),
                "predicted_reply": term(A(V("obs"), "released_reply")),
                "predicted_kind": term(A(V("obs"), "dispatch_path")),
                "status": "unverified",
                "provenance": "graph_prediction_from_conversation_turn",
            }],
            ["add_edge", "agent", "has_local_prediction", "pred", {}],
            ["add_edge", "pred", "from_conversation_observation", "obs", {}],
            ["set_attr", "obs", "prediction_status",
             "prediction_recorded"],
            ["set_attr", "obs", "prediction_key",
             term(A(V("obs"), "source_id"))],
        ],
        "batch": False,
    })

    # 2. Explicit correction linked to a prediction mints a failed-prediction
    #    residual.  A correction does not identify the correct side: agreement
    #    stays unknown and pursuit requests an independent outcome.
    residual_key_corr = ToJsonString(MkDict([
        L("kind"), L("correction_residual"),
        L("correction"), A(V("corr"), "correction_key"),
        L("prediction"), A(V("pred"), "prediction_key"),
    ]))
    rules.append({
        "name": "lsc_mint_residual_for_correction",
        "area": "local_signal_learning",
        "order": 20,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_correction_observation", "corr"],
            ["agent", "has_local_prediction", "pred"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("corr"), "status"), L("observed")),
            Not(Eq(A(V("corr"), "target_source_id"), L(""))),
            Or(Eq(A(V("corr"), "target_source_id"),
                  A(V("pred"), "prediction_key")),
               Eq(A(V("corr"), "target_source_id"),
                  A(V("pred"), "source_id"))),
            Not(Exists(NodesOfType(RESIDUAL_TYPE), "prior", And(
                Eq(A(V("prior"), "residual_key"), residual_key_corr),
            ))),
        ),
        "effects": [
            ["add_node", "res", RESIDUAL_TYPE, {
                "residual_key": term(residual_key_corr),
                "prediction_key": term(A(V("pred"), "prediction_key")),
                "source_id": term(A(V("pred"), "source_id")),
                "session_id": term(A(V("pred"), "session_id")),
                "correction_session_id": term(
                    A(V("corr"), "session_id")),
                "residual_kind": "explicit_correction",
                "observed_basis": "correction",
                "outcome_agreement": "unknown",
                "status": "open",
                "pursuit_status": "open",
                "correction_key": term(A(V("corr"), "correction_key")),
                "provenance": "graph_prediction_residual_from_correction",
            }],
            ["add_edge", "agent", "has_local_prediction_residual",
             "res", {}],
            ["add_edge", "res", "about_prediction", "pred", {}],
            ["add_edge", "res", "from_correction", "corr", {}],
            ["set_attr", "corr", "status", "linked_residual"],
            ["set_attr", "pred", "status", "challenged"],
            ["set_attr", "pred", "challenged_by_correction",
             term(A(V("corr"), "correction_key"))],
        ],
        "batch": False,
    })

    # 3. An explicit correction with no explicit link to a prediction is filed
    #    as an unresolved concern (no inferred cross-turn/cross-session link).
    rules.append({
        "name": "lsc_open_concern_for_unlinked_correction",
        "area": "local_signal_learning",
        "order": 21,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_correction_observation", "corr"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("corr"), "status"), L("observed")),
            Or(
                Eq(A(V("corr"), "target_source_id"), L("")),
                Not(Exists(NodesOfType(PREDICTION_TYPE), "pred", Or(
                    Eq(A(V("pred"), "prediction_key"),
                       A(V("corr"), "target_source_id")),
                    Eq(A(V("pred"), "source_id"),
                       A(V("corr"), "target_source_id")),
                ))),
            ),
            Not(Exists(NodesOfType(CONCERN_TYPE), "prior", And(
                Eq(A(V("prior"), "concern_key"),
                   A(V("corr"), "correction_key")),
            ))),
        ),
        "effects": [
            ["add_node", "concern", CONCERN_TYPE, {
                "concern_key": term(A(V("corr"), "correction_key")),
                "concern_kind": "explicit_correction",
                "content_lower": term(A(V("corr"), "correction_text_lower")),
                "session_id": term(A(V("corr"), "session_id")),
                "target_source_id": term(
                    A(V("corr"), "target_source_id")),
                "source_status": "unresolved_correction",
                "status": "unresolved",
                "pursuit_status": "open",
                "provenance": "graph_unlinked_correction_concern",
            }],
            ["add_edge", "agent", "has_local_concern", "concern", {}],
            ["add_edge", "concern", "from_correction", "corr", {}],
            ["set_attr", "corr", "status", "concern_filed"],
        ],
        "batch": False,
    })

    # 4. Structured unresolved concern snapshot -> active concern node.
    rules.append({
        "name": "lsc_open_concern_for_observation",
        "area": "local_signal_learning",
        "order": 22,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_concern_observation", "cobs"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("cobs"), "status"), L("observed")),
            source_status_unresolved("cobs"),
            Not(Exists(NodesOfType(CONCERN_TYPE), "prior", And(
                Eq(A(V("prior"), "concern_key"),
                   A(V("cobs"), "concern_key")),
            ))),
        ),
        "effects": [
            ["add_node", "concern", CONCERN_TYPE, {
                "concern_key": term(A(V("cobs"), "concern_key")),
                "concern_kind": term(A(V("cobs"), "concern_kind")),
                "content_lower": term(A(V("cobs"), "content_lower")),
                "session_id": term(A(V("cobs"), "session_id")),
                "target_source_id": term(
                    A(V("cobs"), "target_source_id")),
                "source_status": term(A(V("cobs"), "source_status")),
                "status": "unresolved",
                "pursuit_status": "open",
                "provenance": "graph_structured_concern_observation",
            }],
            ["add_edge", "agent", "has_local_concern", "concern", {}],
            ["add_edge", "concern", "from_concern_observation", "cobs", {}],
            ["set_attr", "cobs", "status", "concern_filed"],
        ],
        "batch": False,
    })

    # 5. Source reports resolved/retired/processed -> retire concern.
    rules.append({
        "name": "lsc_retire_concern_on_resolved_observation",
        "area": "local_signal_learning",
        "order": 23,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_concern_observation", "cobs"],
            ["agent", "has_local_concern", "concern"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("cobs"), "status"), L("observed")),
            source_status_resolved("cobs"),
            Eq(A(V("concern"), "concern_key"),
               A(V("cobs"), "concern_key")),
            Eq(A(V("concern"), "status"), L("unresolved")),
        ),
        "effects": [
            ["set_attr", "concern", "status", "retired"],
            ["set_attr", "concern", "pursuit_status", "source_resolved"],
            ["set_attr", "concern", "resolution_source_status",
             term(A(V("cobs"), "source_status"))],
            ["add_edge", "concern", "retired_by_concern_observation",
             "cobs", {}],
            ["set_attr", "cobs", "status", "retirement_recorded"],
        ],
        "batch": False,
    })

    # 5b. A resolved/retired explicit-correction concern observation retires
    #     the open prediction residual it originally opened.
    rules.append({
        "name": "lsc_retire_residual_on_resolved_correction_basis",
        "area": "local_signal_learning",
        "order": 23,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_concern_observation", "cobs"],
            ["agent", "has_local_prediction_residual", "res"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("cobs"), "status"), L("observed")),
            source_status_resolved("cobs"),
            Eq(A(V("res"), "status"), L("open")),
            Eq(A(V("res"), "correction_key"),
               A(V("cobs"), "concern_key")),
        ),
        "effects": [
            ["set_attr", "res", "status", "retired"],
            ["set_attr", "res", "pursuit_status", "source_resolved"],
            ["set_attr", "res", "resolution_source_status",
             term(A(V("cobs"), "source_status"))],
            ["add_edge", "res", "retired_by_concern_observation",
             "cobs", {}],
        ],
        "batch": False,
    })

    # 6. Semantic dedup/retirement: keep one unresolved concern per
    #    (kind, content_lower); retire legacy duplicates deterministically.
    rules.append({
        "name": "lsc_retire_duplicate_concerns",
        "area": "local_signal_learning",
        "order": 24,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_concern", "sc"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("sc"), "status"), L("unresolved")),
            Not(Eq(V("sc"), Argmin(
                Filter(NodesOfType(CONCERN_TYPE), "y", And(
                    Eq(A(V("y"), "status"), L("unresolved")),
                    Eq(A(V("y"), "concern_kind"),
                       A(V("sc"), "concern_kind")),
                    Eq(A(V("y"), "content_lower"),
                       A(V("sc"), "content_lower")),
                )),
                "z", V("z")))),
        ),
        "effects": [
            ["set_attr", "sc", "status", "retired"],
            ["set_attr", "sc", "pursuit_status", "duplicate_retired"],
        ],
        "batch": False,
    })

    # 7. Graph-issued discriminating observation request for an open residual.
    rules.append({
        "name": "lsc_request_observation_for_residual",
        "area": "local_signal_learning",
        "order": 30,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_prediction_residual", "res"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("res"), "status"), L("open")),
            Eq(A(V("res"), "observed_basis"), L("correction")),
            Eq(A(V("res"), "outcome_agreement"), L("unknown")),
            Not(Eq(A(V("res"), "pursuit_status"),
                   L("observation_requested"))),
            Not(Eq(A(V("res"), "pursuit_status"), L("observation_observed"))),
            Not(Exists(NodesOfType(REQUEST_TYPE), "prior", And(
                Eq(A(V("prior"), "target_key"),
                   A(V("res"), "residual_key")),
            ))),
        ),
        "effects": [
            ["add_node", "req", REQUEST_TYPE, {
                "request_key": term(A(V("res"), "residual_key")),
                "target_kind": "prediction_residual",
                "target_key": term(A(V("res"), "residual_key")),
                "prediction_key": term(A(V("res"), "prediction_key")),
                "source_id": term(A(V("res"), "source_id")),
                "session_id": term(A(V("res"), "session_id")),
                "requested_observation":
                    "independent_outcome_for_predicted_action",
                "discriminating_dimension":
                    "outcome_agreement_with_prediction",
                "residual_kind": term(A(V("res"), "residual_kind")),
                "status": "pending",
                "provenance": "graph_prediction_residual_observation_request",
            }],
            ["add_edge", "agent", "has_local_discriminating_request", "req",
             {}],
            ["add_edge", "req", "requests_observation_for", "res", {}],
            ["set_attr", "res", "pursuit_status", "observation_requested"],
            ["set_attr", "res", "observation_request_key",
             term(A(V("res"), "residual_key"))],
        ],
        "batch": False,
    })

    # 8. Graph-issued discriminating request for an unresolved concern.
    rules.append({
        "name": "lsc_request_observation_for_concern",
        "area": "local_signal_learning",
        "order": 31,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_concern", "concern"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("concern"), "status"), L("unresolved")),
            Or(Eq(A(V("concern"), "pursuit_status"), L("open")),
               Eq(A(V("concern"), "pursuit_status"), L("new"))),
            Not(Exists(NodesOfType(REQUEST_TYPE), "prior", And(
                Eq(A(V("prior"), "target_key"),
                   A(V("concern"), "concern_key")),
            ))),
        ),
        "effects": [
            ["add_node", "req", REQUEST_TYPE, {
                "request_key": term(A(V("concern"), "concern_key")),
                "target_kind": "concern",
                "target_key": term(A(V("concern"), "concern_key")),
                "source_id": term(A(V("concern"), "target_source_id")),
                "session_id": term(A(V("concern"), "session_id")),
                "concern_kind": term(A(V("concern"), "concern_kind")),
                "requested_observation":
                    "independent_outcome_or_explicit_clarification",
                "discriminating_dimension":
                    "unresolved_concern_observation",
                "status": "pending",
                "provenance": "graph_unresolved_concern_observation_request",
            }],
            ["add_edge", "agent", "has_local_discriminating_request", "req",
             {}],
            ["add_edge", "req", "requests_observation_for", "concern", {}],
            ["set_attr", "concern", "pursuit_status",
             "observation_requested"],
            ["set_attr", "concern", "observation_request_key",
             term(A(V("concern"), "concern_key"))],
        ],
        "batch": False,
    })

    # 9. Independent outcome confirms a prediction only on explicit target
    #    linkage AND an explicit equal observed value.
    rules.append({
        "name": "lsc_confirm_prediction_from_outcome",
        "area": "local_signal_learning",
        "order": 40,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_independent_outcome", "out"],
            ["agent", "has_local_prediction", "pred"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("out"), "status"), L("observed")),
            target_match_outcome_prediction("out", "pred"),
            outcome_matches_prediction_nonempty("out", "pred"),
            Not(Eq(A(V("pred"), "status"), L("confirmed"))),
        ),
        "effects": [
            ["set_attr", "pred", "status", "confirmed"],
            ["add_edge", "pred", "confirmed_by_outcome", "out", {}],
            ["set_attr", "out", "status", "linked_confirmed"],
        ],
        "batch": False,
    })

    # 10. Independent outcome mismatching the prediction mints a failure
    #     residual; missing observed value stays pending (no fabricated
    #     failure).
    residual_key_out = ToJsonString(MkDict([
        L("kind"), L("outcome_mismatch_residual"),
        L("outcome"), A(V("out"), "outcome_key"),
        L("prediction"), A(V("pred"), "prediction_key"),
    ]))
    rules.append({
        "name": "lsc_mint_outcome_mismatch_residual",
        "area": "local_signal_learning",
        "order": 41,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_independent_outcome", "out"],
            ["agent", "has_local_prediction", "pred"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("out"), "status"), L("observed")),
            target_match_outcome_prediction("out", "pred"),
            outcome_mismatches_prediction_nonempty("out", "pred"),
            Not(Exists(NodesOfType(RESIDUAL_TYPE), "prior", And(
                Eq(A(V("prior"), "residual_key"), residual_key_out),
            ))),
        ),
        "effects": [
            ["add_node", "res", RESIDUAL_TYPE, {
                "residual_key": term(residual_key_out),
                "prediction_key": term(A(V("pred"), "prediction_key")),
                "source_id": term(A(V("pred"), "source_id")),
                "session_id": term(A(V("pred"), "session_id")),
                "outcome_session_id": term(A(V("out"), "session_id")),
                "residual_kind": "independent_outcome_mismatch",
                "observed_basis": "independent_outcome",
                "outcome_agreement": "mismatch",
                "observed_value": term(A(V("out"), "observed_value")),
                "status": "open",
                "pursuit_status": "outcome_recorded",
                "outcome_key": term(A(V("out"), "outcome_key")),
                "provenance":
                    "graph_prediction_residual_from_independent_outcome",
            }],
            ["add_edge", "agent", "has_local_prediction_residual",
             "res", {}],
            ["add_edge", "res", "about_prediction", "pred", {}],
            ["add_edge", "res", "from_independent_outcome", "out", {}],
            ["set_attr", "pred", "status", "challenged"],
            ["set_attr", "out", "status", "linked_mismatch"],
        ],
        "batch": False,
    })

    # 11. A confirming independent outcome retires an existing open residual.
    rules.append({
        "name": "lsc_retire_residual_confirmed",
        "area": "local_signal_learning",
        "order": 42,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_independent_outcome", "out"],
            ["agent", "has_local_prediction", "pred"],
            ["agent", "has_local_prediction_residual", "res"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("pred"), "status"), L("confirmed")),
            Eq(A(V("res"), "prediction_key"),
               A(V("pred"), "prediction_key")),
            Eq(A(V("res"), "status"), L("open")),
            target_match_outcome_prediction("out", "pred"),
            outcome_matches_prediction_nonempty("out", "pred"),
        ),
        "effects": [
            ["set_attr", "res", "status", "retired"],
            ["set_attr", "res", "outcome_agreement", "confirmed"],
            ["set_attr", "res", "pursuit_status", "confirmed_by_outcome"],
            ["add_edge", "res", "confirmed_by_outcome", "out", {}],
        ],
        "batch": False,
    })

    # 12. Independent outcome fulfils a pending residual request when it
    #     explicitly targets that prediction/source.
    rules.append({
        "name": "lsc_fulfill_residual_request_from_outcome",
        "area": "local_signal_learning",
        "order": 43,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_discriminating_request", "req"],
            ["req", "requests_observation_for", "res"],
            ["agent", "has_local_independent_outcome", "out"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("req"), "target_kind"), L("prediction_residual")),
            Or(Eq(A(V("out"), "target_prediction_key"),
                  A(V("res"), "prediction_key")),
               Eq(A(V("out"), "target_source_id"),
                  A(V("res"), "source_id"))),
            Not(Eq(A(V("out"), "status"), L("observed_unused"))),
        ),
        "effects": [
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_outcome_key",
             term(A(V("out"), "outcome_key"))],
            ["set_attr", "req", "outcome_kind",
             term(A(V("out"), "outcome_kind"))],
            ["add_edge", "req", "fulfilled_by_outcome", "out", {}],
            ["set_attr", "res", "pursuit_status", "observation_observed"],
            ["set_attr", "res", "observed_outcome_key",
             term(A(V("out"), "outcome_key"))],
        ],
        "batch": False,
    })

    # 13. Independent outcome fulfils a pending concern request only on
    #     explicit concern-key (or explicit source-id) linkage.
    rules.append({
        "name": "lsc_fulfill_concern_request_from_outcome",
        "area": "local_signal_learning",
        "order": 44,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_discriminating_request", "req"],
            ["req", "requests_observation_for", "concern"],
            ["agent", "has_local_independent_outcome", "out"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("req"), "target_kind"), L("concern")),
            Or(
                Eq(A(V("out"), "target_concern_key"),
                   A(V("concern"), "concern_key")),
                And(
                    Not(Eq(A(V("concern"), "target_source_id"), L(""))),
                    Eq(A(V("out"), "target_source_id"),
                       A(V("concern"), "target_source_id")),
                ),
            ),
        ),
        "effects": [
            ["set_attr", "req", "status", "fulfilled"],
            ["set_attr", "req", "fulfilled_outcome_key",
             term(A(V("out"), "outcome_key"))],
            ["set_attr", "req", "outcome_kind",
             term(A(V("out"), "outcome_kind"))],
            ["add_edge", "req", "fulfilled_by_outcome", "out", {}],
            ["set_attr", "concern", "pursuit_status",
             "observation_observed"],
            ["set_attr", "concern", "observed_outcome_key",
             term(A(V("out"), "outcome_key"))],
            ["set_attr", "concern", "observed_outcome_kind",
             term(A(V("out"), "outcome_kind"))],
            ["add_edge", "concern", "observed_by_outcome", "out", {}],
        ],
        "batch": False,
    })

    # 14. Retire a pending request when its target was closed/retired
    #     (resolved concern or confirmed residual).  Unknowns stay pending.
    rules.append({
        "name": "lsc_retire_request_for_closed_concern",
        "area": "local_signal_learning",
        "order": 45,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_discriminating_request", "req"],
            ["req", "requests_observation_for", "concern"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("req"), "target_kind"), L("concern")),
            Not(Eq(A(V("concern"), "status"), L("unresolved"))),
        ),
        "effects": [
            ["set_attr", "req", "status", "retired_target_closed"],
            ["set_attr", "req", "resolution_reason",
             term(A(V("concern"), "status"))],
        ],
        "batch": False,
    })
    rules.append({
        "name": "lsc_retire_request_for_closed_residual",
        "area": "local_signal_learning",
        "order": 46,
        "latency_class": "soft_realtime",
        "match": [
            ["agent", "has_local_signal_policy", "pol"],
            ["agent", "has_local_discriminating_request", "req"],
            ["req", "requests_observation_for", "res"],
        ],
        "where": And(
            policy_observe(),
            Eq(A(V("req"), "status"), L("pending")),
            Eq(A(V("req"), "target_kind"), L("prediction_residual")),
            Or(Eq(A(V("res"), "status"), L("confirmed")),
               Eq(A(V("res"), "status"), L("retired"))),
        ),
        "effects": [
            ["set_attr", "req", "status", "retired_target_closed"],
            ["set_attr", "req", "resolution_reason",
             term(A(V("res"), "status"))],
        ],
        "batch": False,
    })

    policy = {
        "local_id": 1,
        "type": POLICY_TYPE,
        "attrs": {
            "name": "local_signal_learning_v1",
            "enabled": 0.0,
            "observe": 0.0,
        },
    }
    production_specs = [
        ("Agent", "has_local_signal_policy", POLICY_TYPE),
        ("Agent", "has_local_conversation_observation", OBSERVATION_TYPE),
        ("Agent", "has_local_prediction", PREDICTION_TYPE),
        ("Agent", "has_local_correction_observation", CORRECTION_TYPE),
        ("Agent", "has_local_concern_observation",
         CONCERN_OBSERVATION_TYPE),
        ("Agent", "has_local_independent_outcome",
         INDEPENDENT_OUTCOME_TYPE),
        ("Agent", "has_local_prediction_residual", RESIDUAL_TYPE),
        ("Agent", "has_local_concern", CONCERN_TYPE),
        ("Agent", "has_local_discriminating_request", REQUEST_TYPE),
        (PREDICTION_TYPE, "from_conversation_observation",
         OBSERVATION_TYPE),
        (RESIDUAL_TYPE, "about_prediction", PREDICTION_TYPE),
        (RESIDUAL_TYPE, "from_correction", CORRECTION_TYPE),
        (RESIDUAL_TYPE, "from_independent_outcome",
         INDEPENDENT_OUTCOME_TYPE),
        (RESIDUAL_TYPE, "confirmed_by_outcome", INDEPENDENT_OUTCOME_TYPE),
        (RESIDUAL_TYPE, "retired_by_concern_observation",
         CONCERN_OBSERVATION_TYPE),
        (CONCERN_TYPE, "from_concern_observation",
         CONCERN_OBSERVATION_TYPE),
        (CONCERN_TYPE, "from_correction", CORRECTION_TYPE),
        (CONCERN_TYPE, "retired_by_concern_observation",
         CONCERN_OBSERVATION_TYPE),
        (CONCERN_TYPE, "observed_by_outcome", INDEPENDENT_OUTCOME_TYPE),
        (REQUEST_TYPE, "requests_observation_for", RESIDUAL_TYPE),
        (REQUEST_TYPE, "requests_observation_for", CONCERN_TYPE),
        (REQUEST_TYPE, "fulfilled_by_outcome", INDEPENDENT_OUTCOME_TYPE),
        (PREDICTION_TYPE, "confirmed_by_outcome", INDEPENDENT_OUTCOME_TYPE),
    ]
    productions = []
    for index, (src, edge, tgt) in enumerate(production_specs):
        productions.append({
            "provenance": f"local_signal_learning:edge-{index}",
            "src": {"type": src, "var": "s"},
            "edge_type": edge,
            "tgt": {"type": tgt, "var": "t"},
        })
    manifest = {
        "id": "local_conversation_signal_learning",
        "version": "1.0.0",
        "depends_on": [
            "local_cue_category_learning",
        ],
        "area": "learning",
        "description": (
            "Opt-in graph-native intake/pursuit for live local conversation "
            "observations, explicit corrections, independently observable "
            "outcome signals and unresolved concerns: prediction minting, "
            "failed-prediction residuals, graph-issued discriminating "
            "observation requests, explicit-target outcome confirmation/"
            "mismatch, semantic-key dedup, resolved retirement and unknown/"
            "pending preservation. No teacher requests, expected labels or "
            "ordinary-text truth inference live here."),
        "microtheory": {
            "name": "local_conversation_signal_learning",
            "description": (
                "An observation, an explicit correction, an independent "
                "outcome and held-out validation are distinct evidence; a "
                "correction or concern never becomes truth without an "
                "independently observable targeted outcome."),
        },
        "nodes": [policy],
        "edges": [
            {"src": {"role": "agent_root"},
             "type": "has_local_signal_policy", "tgt": {"local": 1},
             "attrs": {}},
        ],
        "productions": productions,
        "rules": rules,
    }
    return manifest


def main() -> None:
    output = ROOT / "seeds/local_conversation_signal_learning.json"
    output.write_text(
        json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
