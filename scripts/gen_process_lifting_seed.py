#!/usr/bin/env python3
"""Author the guarded graph-level process lifting seed (P10.02)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from track_i_seed_lib import (  # noqa: E402
    A, And, Count, Covers, Eq, Exists, Gt, Gte, IfThenElse, IndexAt, IndexedMap, L, Lte, Lt, MapList, MapSet, Max, Plus,
    N, Not, OFFLINE_AREA, ONLINE_AREA, Or, FilterList,
    PAntiUnifyWitness, PFingerprint, PLiftInstantiate, PSupport, StringConcat,
    ToJsonString, T, V, Vec,
    is_none, not_none, policy_on, productions, rule,
)

SEED_ID = "process_lifting"
OUT = ROOT / "seeds" / f"{SEED_ID}.json"


def source_family_rule():
    witness = PAntiUnifyWitness(Vec(A("a", "expr_tree"), A("b", "expr_tree")))
    pair = Vec(V("a"), V("b"))
    sizes = Vec(A("da", "size"), A("db", "size"))
    already = Exists(N("agent", "has_lifted_process_family"), "old",
                     Eq(A("old", "source_pair"), pair))
    return rule(
        "pl_mint_witnessed_family", OFFLINE_AREA, 30,
        "Retain a structural family only from two distinct-domain source schemas and their exact anti-unification witnesses.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_process_schema", "a"], ["agent", "has_process_schema", "b"],
         ["agent", "has_process_domain", "da"], ["agent", "has_process_domain", "db"]],
        And(policy_on(), Eq(A("pol", "enabled"), L(1.0)), Lt(V("a"), V("b")),
            Lt(Count(N("agent", "has_lifted_process_family")), A("pol", "max_sources")),
            Eq(A("a", "domain"), A("da", "name")), Eq(A("b", "domain"), A("db", "name")),
            Gt(A("da", "size"), L(1)), Gt(A("db", "size"), L(1)),
            Not(Eq(A("da", "size"), A("db", "size"))),
            Not(Eq(A("a", "domain"), A("b", "domain"))),
            Eq(A("a", "kind"), A("b", "kind")),
            Eq(A("a", "domain_kind"), A("b", "domain_kind")),
            Eq(A("a", "operator"), L("commutator")),
            Eq(A("b", "operator"), L("commutator")),
            Not(Eq(A("a", "expr_tree"), L(None))),
            Not(Eq(A("b", "expr_tree"), L(None))), Not(already)),
        [["add_node", "f", "LiftedProcessFamily", {
            "status": "witnessed_candidate", "kind": T(A("a", "kind")),
            "domain_kind": T(A("a", "domain_kind")),
            "template": T(witness), "witness_count": 2,
            "source_pair": T(pair), "source_domains": T(Vec(A("a", "domain"), A("b", "domain"))),
            "source_sizes": T(sizes), "max_source_size": T(Max(A("da", "size"), A("db", "size"))),
            "provenance": "anti_unify_witness", "effect_evaluation": "unverified_template",
        }],
         ["add_edge", "agent", "has_lifted_process_family", "f", {}],
         ["add_edge", "f", "has_source_schema", "a", {}],
         ["add_edge", "f", "has_source_schema", "b", {}]],
        batch=False)


def target_instance_rule():
    params = PLiftInstantiate(A("f", "template"), A("f", "source_sizes"), A("d", "size"))
    fingerprint = PFingerprint(params, A("d", "probes"))
    already = Exists(N("f", "has_lifted_instance"), "old",
                     Eq(A("old", "domain"), A("d", "name")))
    return rule(
        "pl_instantiate_unseen_size", OFFLINE_AREA, 31,
        "Instantiate only size-tracking witnesses on a larger unseen domain, then require an exact native effect fingerprint there.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_lifted_process_family", "f"],
         ["agent", "has_process_domain", "d"]],
        And(policy_on(), Eq(A("pol", "enabled"), L(1.0)),
            Eq(A("pol", "unseen_size_enabled"), L(1.0)),
            Eq(A("f", "status"), L("witnessed_candidate")),
            Eq(A("f", "domain_kind"), A("d", "kind")),
            Gt(A("d", "size"), A("f", "max_source_size")),
            Lte(A("d", "size"), A("pol", "max_size")),
            not_none(A("d", "probes")), not_none(fingerprint),
            Not(Eq(fingerprint, A("d", "identity_fingerprint"))),
            Not(already)),
        [["add_node", "s", "ProcessSchema", {
            "kind": T(L("permutation")), "domain": T(A("d", "name")),
            "domain_kind": T(A("d", "kind")), "name": T(StringConcat(L("lifted:"), A("f", "name"), L(":"), A("d", "name"))),
            "params": T(params), "fingerprint": T(fingerprint), "support": T(PSupport(params)),
            "cost": T(L(1.0)), "provenance": "lifted_from_witness", "operator": "lifted_commutator",
            "expr_tree": T(A("f", "template")), "status": "active", "invented": 1,
            "fingerprint_checked": 1, "dedup_checked": 1, "indexed": 1,
            "effect_evaluation": "exact:native_lift_on_target_probes",
            "verification_receipt": "native_target_domain_fingerprint",
            "model_epoch": T(A("d", "model_epoch")), "frame_epoch": T(A("d", "frame_epoch")),
            "probe_epoch": T(A("d", "probe_epoch")),
        }],
         ["add_edge", "agent", "has_process_schema", "s", {}],
         ["add_edge", "d", "has_held_process", "s", {}],
         ["add_edge", "f", "has_lifted_instance", "s", {}],
         ["add_edge", "s", "lifted_from_family", "f", {}]],
        batch=False)


def _eligible_transfer_source(procedure):
    return Or(And(Eq(A(procedure, "evidence_status"), L("whole_path_receipt_verified")),
                  Or(Eq(A(procedure, "transfer_partition_role"), L(None)),
                     Eq(A(procedure, "transfer_partition_role"), L("source_witness")))),
              And(Eq(A(procedure, "evidence_status"),
                     L("revision_held_out_receipts_verified")),
                  Eq(A(procedure, "transfer_partition_role"), L("source_witness"))))


def _procedure_induced_step_coverage(procedure):
    steps = N(procedure, "has_procedure_step")
    has_supported_effect = Exists(
        N("evidence_covered_step", "supported_by_transition_hypothesis"),
        "current_effect_hypothesis",
        And(Eq(A("current_effect_hypothesis", "status"), L("candidate")),
            Gte(A("current_effect_hypothesis", "support_count"), L(2.0)),
            Gte(Count(N("evidence_covered_step",
                        "has_induced_transition_evidence")), L(2))))
    supported = FilterList(
        steps, "evidence_covered_step", has_supported_effect)
    return Eq(Count(supported), Count(steps))


def _induced_step_gate(policy, step):
    supported_hypothesis = Exists(
        N(step, "supported_by_transition_hypothesis"), "current_effect_hypothesis",
        And(Eq(A("current_effect_hypothesis", "status"), L("candidate")),
            Gte(A("current_effect_hypothesis", "support_count"), L(2.0))))
    return Or(Eq(A(policy, "require_induced_effect_evidence_for_transfer"), L(0.0)),
              And(supported_hypothesis,
                  Gte(Count(N(step, "has_induced_transition_evidence")), L(2))))


def _measured_profile_step_gate(policy, step):
    profile_matches_step = Exists(
        N(step, "has_action_profile_observation"), "measured_profile",
        And(Eq(A("measured_profile", "status"), L("verified")),
            Eq(A("measured_profile", "action_request_id"),
               A(step, "source_request_id")),
            Eq(A("measured_profile", "sink_receipt_id"),
               A(step, "source_receipt_id")),
            Eq(A("measured_profile", "source_epoch"), A(step, "source_epoch")),
            Eq(A("measured_profile", "observed_state_key"),
               A(step, "expected_state_key")),
            Eq(A("measured_profile", "observed_duration"),
               A(step, "effect_duration")),
            Eq(A("measured_profile", "observed_effort"),
               A(step, "required_effort")),
            Eq(A("measured_profile", "observed_intervention_unit"),
               A(step, "intervention_unit"))))
    return Or(Eq(A(policy, "require_measured_action_profiles_for_transfer"), L(0.0)),
              And(Eq(A(step, "profile_evidence_status"), L("sink_measured")),
                  profile_matches_step))


def _measured_profile_coverage(policy, procedure):
    steps = N(procedure, "has_procedure_step")
    measured = FilterList(steps, "measured_profiled_step",
                          _measured_profile_step_gate(policy, "measured_profiled_step"))
    return Or(Eq(A(policy, "require_measured_action_profiles_for_transfer"), L(0.0)),
              Eq(Count(measured), Count(steps)))


def _authority_scope_step_gate(policy, step):
    """Require one receipt-linked target action with matching scoped authority."""
    scope = "authority_scope"
    action = "authority_scope_action"
    authorization = "authority_scope_authorization"
    scoped_action = Exists(
        N(step, "derived_from_action_request"), action,
        And(Eq(A(action, "request_id"), A(step, "source_request_id")),
            Eq(A(action, "sink_receipt_id"), A(step, "source_receipt_id")),
            Eq(A(action, "authority_scope_token"), A(scope, "scope_token")),
            Eq(Count(N(action, "has_action_authorization")), L(1)),
            Exists(N(action, "has_action_authorization"), authorization,
                   And(Eq(A(authorization, "status"), L("consumed")),
                       Eq(A(authorization, "request_id"), A(action, "request_id")),
                       Eq(A(authorization, "action_key"), A(action, "action_key")),
                       Eq(A(authorization, "sink_route"), A(action, "sink_route")),
                       Eq(A(authorization, "source_epoch"), A(action, "source_epoch")),
                       Eq(A(authorization, "authority_scope_token"),
                          A(action, "authority_scope_token"))))))
    scope_evidence = Exists(
        N(step, "has_authority_scope"), scope,
        And(Not(Eq(A(scope, "scope_token"), L(None))),
            Not(Eq(A(scope, "scope_token"), L(""))),
            Eq(A(step, "authority_scope_token"), A(scope, "scope_token")),
            scoped_action))
    return Or(Eq(A(policy, "require_authority_scope_for_transfer"), L(0.0)),
              And(Eq(Count(N(step, "has_authority_scope")), L(1)),
                  scope_evidence))


def _authority_scope_window_coverage(policy, procedure, start, length):
    steps = FilterList(
        N(procedure, "has_procedure_step"), "authority_scope_window_step",
        And(Gt(A("authority_scope_window_step", "step_index"), start),
            Lte(A("authority_scope_window_step", "step_index"),
                {"type": "Plus", "items": [start, length]})))
    covered = FilterList(
        steps, "authority_scoped_step",
        _authority_scope_step_gate(policy, "authority_scoped_step"))
    return Or(Eq(A(policy, "require_authority_scope_for_transfer"), L(0.0)),
              And(Eq(Count(steps), length), Eq(Count(covered), Count(steps))))


def _authority_scope_branch_gate(policy, branch, evidence, action, authorization):
    """Require branch evidence to retain its receipt's exact G3 authority scope."""
    scope = "branch_authority_scope"
    valid = Exists(
        N(branch, "has_authority_scope"), scope,
        And(Eq(Count(N(branch, "has_authority_scope")), L(1)),
            Eq(Count(N(action, "has_authority_scope")), L(1)),
            Eq(A(action, "status"), L("emitted")),
            Eq(A(action, "authority_scope_required"), L(True)),
            Eq(A(authorization, "status"), L("consumed")),
            Eq(A(evidence, "task_context_id"), A(action, "task_context_id")),
            Eq(A(evidence, "status"), L("receipt_verified_step_success")),
            Eq(A(authorization, "request_id"), A(action, "request_id")),
            Eq(A(authorization, "action_key"), A(action, "action_key")),
            Eq(A(authorization, "sink_route"), A(action, "sink_route")),
            Eq(A(authorization, "source_epoch"), A(action, "source_epoch")),
            Eq(A(action, "authority_scope_token"), A(scope, "scope_token")),
            Eq(A(branch, "authority_scope_token"), A(scope, "scope_token")),
            Eq(A(authorization, "authority_scope_token"), A(scope, "scope_token")),
            Not(Eq(A(action, "sink_receipt_id"), L(None)))))
    return Or(Eq(A(policy, "require_authority_scope_for_transfer"), L(0.0)), valid)


def _relational_information_gate(policy, evaluation):
    """Keep consequence observations separate from decision weights."""
    evidence = N(evaluation, "has_relational_consequence_evidence")
    valid = FilterList(
        evidence, "ria_evidence",
        And(Eq(A("ria_evidence", "status"), L("relational_evidence_verified")),
            Eq(A("ria_evidence", "relational_comparison_status"), L("preserved")),
            not_none(A("ria_evidence", "target_context_id")),
            not_none(A("ria_evidence", "relational_fact_signature")),
            not_none(A("ria_evidence", "parent_consequence_signature")),
            not_none(A("ria_evidence", "candidate_consequence_signature")),
            Eq(A("ria_evidence", "parent_observed_consequence_signature"),
               A("ria_evidence", "candidate_observed_consequence_signature")),
            Eq(A("ria_evidence", "parent_observed_consequence_signature"),
               A("ria_evidence", "parent_consequence_signature")),
            Eq(A("ria_evidence", "candidate_observed_consequence_signature"),
               A("ria_evidence", "candidate_consequence_signature")),
            not_none(A("ria_evidence", "affected_party_ids")),
            not_none(A("ria_evidence", "per_party_option_changes")),
            not_none(A("ria_evidence", "lost_reachable_options")),
            not_none(A("ria_evidence", "gained_reachable_options")),
            not_none(A("ria_evidence", "resource_burdens")),
            not_none(A("ria_evidence", "effects_along_way")),
            not_none(A("ria_evidence", "feasible_repairs")),
            not_none(A("ria_evidence", "unknowns")),
            not_none(A("ria_evidence", "decision_weight_signature")),
            Eq(A("ria_evidence", "parent_consequence_signature"),
               A("ria_evidence", "candidate_consequence_signature")),
            not_none(A("ria_evidence", "learner_continuity_signature")),
            not_none(A("ria_evidence", "replacement_or_rollback_effects"))))
    complete = And(
        Eq(Count(evidence), A(evaluation, "held_out_case_count")),
        Eq(Count(valid), A(evaluation, "held_out_case_count")),
        Eq(Count(MapSet(valid, "ria_context", A("ria_context", "target_context_id"))),
           A(evaluation, "held_out_case_count")))
    return Or(Eq(A(policy, "require_relational_information_accounting"), L(0.0)),
              And(Eq(A(evaluation, "relational_accounting_status"),
                     L("verified_complete")), complete))


def verify_relational_consequence_evidence_rule():
    """Validate relational records against both native action observations."""
    return rule(
        "pl_verify_relational_consequence_receipts", OFFLINE_AREA, 45,
        "Accept relational records only when parent and candidate outcomes link to native G3 requests, consumed authorizations and verified observations.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "has_revision_evaluation", "evaluation"],
         ["evaluation", "has_relational_consequence_evidence", "evidence"],
         ["evidence", "has_parent_action_request", "parent_action"],
         ["evidence", "has_candidate_action_request", "candidate_action"],
         ["parent_action", "has_action_authorization", "parent_auth"],
         ["parent_action", "has_procedure_action_observation", "parent_obs"],
         ["parent_action", "has_action_profile_observation", "parent_profile"],
         ["candidate_action", "has_action_authorization", "candidate_auth"],
         ["candidate_action", "has_procedure_action_observation", "candidate_obs"],
         ["candidate_action", "has_action_profile_observation", "candidate_profile"]],
        And(policy_on(),
            Eq(A("pol", "require_relational_information_accounting"), L(1.0)),
            Eq(A("evidence", "status"), L("pending")),
            Eq(A("evidence", "evidence_origin"), L("native_g3_relational_observation")),
            Eq(A("parent_action", "status"), L("emitted")),
            Eq(A("candidate_action", "status"), L("emitted")),
            Eq(A("parent_auth", "status"), L("consumed")),
            Eq(A("candidate_auth", "status"), L("consumed")),
            Eq(A("parent_auth", "request_id"), A("parent_action", "request_id")),
            Eq(A("candidate_auth", "request_id"), A("candidate_action", "request_id")),
            Eq(A("parent_auth", "action_key"), A("parent_action", "action_key")),
            Eq(A("candidate_auth", "action_key"), A("candidate_action", "action_key")),
            Eq(A("parent_auth", "sink_route"), A("parent_action", "sink_route")),
            Eq(A("candidate_auth", "sink_route"), A("candidate_action", "sink_route")),
            Eq(A("parent_auth", "source_epoch"), A("parent_action", "source_epoch")),
            Eq(A("candidate_auth", "source_epoch"), A("candidate_action", "source_epoch")),
            Eq(A("parent_obs", "status"), L("verified")),
            Eq(A("candidate_obs", "status"), L("verified")),
            Eq(A("parent_profile", "status"), L("verified")),
            Eq(A("candidate_profile", "status"), L("verified")),
            Eq(A("parent_profile", "evidence_origin"), L("native_sink_measurement")),
            Eq(A("candidate_profile", "evidence_origin"), L("native_sink_measurement")),
            Eq(A("parent_action", "task_context_id"), A("evidence", "target_context_id")),
            Eq(A("candidate_action", "task_context_id"), A("evidence", "target_context_id")),
            Eq(A("evidence", "target_context_id"),
               IndexAt(A("evaluation", "target_context_pair"),
                       A("evidence", "target_context_index"))),
            Eq(A("parent_action", "sink_receipt_id"), A("parent_obs", "sink_receipt_id")),
            Eq(A("candidate_action", "sink_receipt_id"), A("candidate_obs", "sink_receipt_id")),
            Eq(A("parent_action", "request_id"), A("parent_obs", "action_request_id")),
            Eq(A("candidate_action", "request_id"), A("candidate_obs", "action_request_id")),
            Eq(A("parent_action", "request_id"), A("parent_profile", "action_request_id")),
            Eq(A("candidate_action", "request_id"), A("candidate_profile", "action_request_id")),
            Eq(A("parent_action", "sink_receipt_id"), A("parent_profile", "sink_receipt_id")),
            Eq(A("candidate_action", "sink_receipt_id"), A("candidate_profile", "sink_receipt_id")),
            Eq(A("parent_action", "source_epoch"), A("parent_profile", "source_epoch")),
            Eq(A("candidate_action", "source_epoch"), A("candidate_profile", "source_epoch")),
            Eq(A("parent_action", "planner_relational_projection_trace"),
               A("evidence", "parent_planner_relational_projection_trace")),
            Eq(A("candidate_action", "planner_relational_projection_trace"),
               A("evidence", "candidate_planner_relational_projection_trace")),
            Eq(IndexAt(IndexAt(A("parent_action", "planner_relational_projection_trace"), L(0)), L(0)),
               A("evidence", "relational_fact_signature")),
            Eq(IndexAt(IndexAt(A("candidate_action", "planner_relational_projection_trace"), L(0)), L(0)),
               A("evidence", "relational_fact_signature")),
            Eq(IndexAt(IndexAt(A("parent_action", "planner_relational_projection_trace"), L(0)), L(1)),
               A("evidence", "parent_consequence_signature")),
            Eq(IndexAt(IndexAt(A("candidate_action", "planner_relational_projection_trace"), L(0)), L(1)),
               A("evidence", "candidate_consequence_signature")),
            Eq(A("parent_obs", "observed_state_key"), A("evidence", "parent_observed_state_key")),
            Eq(A("candidate_obs", "observed_state_key"), A("evidence", "candidate_observed_state_key")),
            Eq(A("parent_obs", "relational_fact_signature"),
               A("evidence", "relational_fact_signature")),
            Eq(A("candidate_obs", "relational_fact_signature"),
               A("evidence", "relational_fact_signature")),
            Eq(A("parent_obs", "relational_consequence_signature"),
               A("evidence", "parent_consequence_signature")),
            Eq(A("candidate_obs", "relational_consequence_signature"),
               A("evidence", "candidate_consequence_signature")),
            Eq(A("parent_profile", "observed_relational_fact_signature"),
               A("evidence", "relational_fact_signature")),
            Eq(A("candidate_profile", "observed_relational_fact_signature"),
               A("evidence", "relational_fact_signature")),
            Eq(A("parent_profile", "observed_relational_consequence_signature"),
               A("evidence", "parent_observed_consequence_signature")),
            Eq(A("candidate_profile", "observed_relational_consequence_signature"),
               A("evidence", "candidate_observed_consequence_signature")),
            not_none(A("evidence", "relational_fact_signature")),
            not_none(A("evidence", "parent_consequence_signature")),
            not_none(A("evidence", "candidate_consequence_signature")),
            not_none(A("evidence", "parent_observed_consequence_signature")),
            not_none(A("evidence", "candidate_observed_consequence_signature")),
            not_none(A("evidence", "parent_planner_relational_projection_trace")),
            not_none(A("evidence", "candidate_planner_relational_projection_trace")),
            not_none(A("evidence", "affected_party_ids")),
            not_none(A("evidence", "per_party_option_changes")),
            not_none(A("evidence", "lost_reachable_options")),
            not_none(A("evidence", "gained_reachable_options")),
            not_none(A("evidence", "resource_burdens")),
            not_none(A("evidence", "effects_along_way")),
            not_none(A("evidence", "feasible_repairs")),
            not_none(A("evidence", "unknowns")),
            not_none(A("evidence", "decision_weight_signature")),
            not_none(A("evidence", "learner_continuity_signature")),
            not_none(A("evidence", "replacement_or_rollback_effects")),
            not_none(A("evidence", "relational_comparison_status")),
            not_none(A("parent_obs", "relational_fact_signature")),
            not_none(A("candidate_obs", "relational_fact_signature")),
            not_none(A("parent_obs", "relational_consequence_signature")),
            not_none(A("candidate_obs", "relational_consequence_signature"))),
        [["set_attr", "evidence", "status", "relational_evidence_verified"]],
        batch=False)


def summarize_relational_consequence_evidence_rule():
    evidence = N("evaluation", "has_relational_consequence_evidence")
    valid = FilterList(evidence, "ria_evidence",
                       And(Eq(A("ria_evidence", "status"),
                              L("relational_evidence_verified")),
                           Eq(A("ria_evidence", "relational_comparison_status"),
                              L("preserved")),
                           Eq(A("ria_evidence", "parent_observed_consequence_signature"),
                              A("ria_evidence", "candidate_observed_consequence_signature")),
                           Eq(A("ria_evidence", "parent_observed_consequence_signature"),
                              A("ria_evidence", "parent_consequence_signature")),
                           Eq(A("ria_evidence", "candidate_observed_consequence_signature"),
                              A("ria_evidence", "candidate_consequence_signature")),
                           Eq(A("ria_evidence", "parent_consequence_signature"),
                              A("ria_evidence", "candidate_consequence_signature"))))
    context_ids = MapSet(valid, "ria_context", A("ria_context", "target_context_id"))
    context_indexes = MapSet(valid, "ria_context", A("ria_context", "target_context_index"))
    return rule(
        "pl_mark_complete_relational_information_accounting", OFFLINE_AREA, 45,
        "Mark an evaluation complete only when every held-out context has a distinct receipt-verified relational record with separate decision weights.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "has_revision_evaluation", "evaluation"]],
        And(policy_on(),
            Eq(A("pol", "require_relational_information_accounting"), L(1.0)),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            Gt(A("evaluation", "held_out_case_count"), L(1)),
            Eq(Count(evidence), A("evaluation", "held_out_case_count")),
            Eq(Count(valid), A("evaluation", "held_out_case_count")),
            Eq(Count(context_ids), A("evaluation", "held_out_case_count")),
            Eq(Count(context_indexes), A("evaluation", "held_out_case_count")),
            Not(Eq(A("evaluation", "relational_accounting_status"),
                   L("verified_complete")))),
        [["set_attr", "evaluation", "relational_accounting_status", "verified_complete"]],
        batch=False)


def _profile_dimension_count(profile):
    return IfThenElse(Gt(Count(profile), L(0)), Count(IndexAt(profile, L(0))), L(0))


def _induced_role_program_term(procedure):
    ordered_steps = {
        "type": "SortBy", "source": N(procedure, "has_procedure_step"),
        "var_name": "induced_role_step", "key": A("induced_role_step", "step_index"),
    }
    index = V("induced_role_index")
    previous = IndexAt(
        ordered_steps,
        {"type": "Minus", "a": index, "b": L(1)})
    return IndexedMap(
        ordered_steps, "induced_role_step", "induced_role_index",
        Vec(L("step"), index,
            Vec(L("action"), A("induced_role_step", "operation_key")),
            Vec(L("input_state"), A("induced_role_step", "precondition_state_key")),
            Vec(L("effect_state"), A("induced_role_step", "expected_state_key")),
            Vec(L("operation_profile"),
                Vec(L("duration"), A("induced_role_step", "effect_duration")),
                Vec(L("effort"), A("induced_role_step", "required_effort")),
                Vec(L("unit"), A("induced_role_step", "intervention_unit"))),
            Vec(L("input_from_previous_receipt"), Gt(index, L(0))),
            Vec(L("previous_effect_matches_input"),
                IfThenElse(Eq(index, L(0)), L(True),
                           Eq({"type": "Attr", "node": previous,
                               "key": "expected_state_key"},
                              A("induced_role_step", "precondition_state_key")))),
            Vec(L("effect_signature"),
                Vec(L("value_channels"), _profile_dimension_count(
                    A("induced_role_step", "effect_values"))),
                Vec(L("width_channels"), _profile_dimension_count(
                    A("induced_role_step", "effect_widths"))))))


def materialize_induced_role_program_rule():
    return rule(
        "pl_materialize_role_program_from_induced_receipt_linked_steps",
        OFFLINE_AREA, 37,
        "When explicitly required for transfer, derive the role program from ordered procedure steps whose effects have repeated receipt support.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"]],
        And(policy_on(),
            Eq(A("pol", "require_induced_effect_evidence_for_transfer"), L(1.0)),
            Eq(A("pol", "require_measured_action_profiles_for_transfer"), L(0.0)),
            Eq(A("target", "status"), L("candidate")),
            Eq(Count(N("target", "has_procedure_step")), A("target", "step_count")),
            Gte(A("target", "step_count"), L(1)),
            _procedure_induced_step_coverage("target"),
            Not(Eq(A("target", "role_program_provenance"),
                   L("receipt_induced_procedure_steps")))),
        [["set_attr", "target", "path_role_program_term", T(A("target", "role_program_term"))],
         ["set_attr", "target", "role_program_term", T(_induced_role_program_term("target"))],
         ["set_attr", "target", "role_program_provenance",
          "receipt_induced_procedure_steps"]],
        batch=False)


def materialize_target_role_program_from_receipts_rule():
    """Build target alignment roles from its own authorized observed steps."""
    steps = N("target", "has_procedure_step")
    return rule(
        "pl_materialize_target_role_program_from_verified_observations",
        OFFLINE_AREA, 38,
        "Derive target action and state roles from every target-local action, consumed authorization and verified observed effect before cross-domain binding; retain planned profiles as projections.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"]],
        And(policy_on(),
            Eq(A("pol", "require_induced_effect_evidence_for_transfer"), L(1.0)),
            Eq(A("target", "status"), L("candidate")),
            Or(Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
               And(Eq(A("target", "revision_kind"),
                      L("expand_guarded_recovery_branch")),
                   Eq(A("target", "evidence_status"),
                      L("revision_held_out_receipts_verified")),
                   Eq(A("target", "transfer_partition_role"), L("target_held_out")))),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            Gt(A("target", "step_count"), L(0)),
            Eq(Count(steps), A("target", "step_count")),
            _verified_procedure_history("target", "observed_role"),
            Not(_procedure_induced_step_coverage("target")),
            Not(Eq(A("target", "role_program_provenance"),
                   L("receipt_verified_target_history")))),
        [["set_attr", "target", "path_role_program_term",
          T(A("target", "role_program_term"))],
         ["set_attr", "target", "role_program_term",
          T(_induced_role_program_term("target"))],
         ["set_attr", "target", "role_program_provenance",
          "receipt_verified_target_history"]],
        batch=False)


def invalidate_family_on_disputed_induced_effect_rule():
    return rule(
        "pl_invalidate_family_with_disputed_induced_step_effect", OFFLINE_AREA, 38,
        "Retire a transfer family when a source step's induced effect is disputed by a later observation.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_program_family", "family"],
         ["family", "has_source_procedure", "source"],
         ["source", "has_procedure_step", "step"],
         ["step", "supported_by_transition_hypothesis", "hypothesis"]],
        And(policy_on(),
            Eq(A("pol", "require_induced_effect_evidence_for_transfer"), L(1.0)),
            Eq(A("family", "status"), L("witnessed_candidate")),
            Eq(A("hypothesis", "status"), L("disputed"))),
        [["set_attr", "family", "status", "disputed_source_effect"],
         ["set_attr", "family", "transfer_eligibility", "revoked_by_counterexample"]],
        batch=False)


def revoke_binding_to_disputed_effect_family_rule():
    return rule(
        "pl_revoke_qualified_binding_to_disputed_effect_family", OFFLINE_AREA, 39,
        "Disable a qualified binding when its evidence-gated source family is invalidated.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "binds_procedure_family", "family"]],
        And(policy_on(),
            Eq(A("pol", "require_induced_effect_evidence_for_transfer"), L(1.0)),
            Eq(A("family", "status"), L("disputed_source_effect")),
            Eq(A("binding", "status"), L("target_qualified"))),
        [["set_attr", "binding", "status", "revoked"],
         ["set_attr", "binding", "execution_eligible", False],
         ["set_attr", "binding", "executable", False],
         ["set_attr", "binding", "revocation_reason", "disputed_induced_source_effect"]],
        batch=False)


def procedure_family_rule():
    """Anti-unify whole-path or held-out-qualified revision traces as a proposal."""
    pair = Vec(A("a", "procedure_id"), A("b", "procedure_id"))
    source_a_units = MapList(
        A("a", "role_program_term"), "unit_step",
        IndexAt(IndexAt(V("unit_step"), L(5)), L(3)))
    source_b_units = MapList(
        A("b", "role_program_term"), "unit_step",
        IndexAt(IndexAt(V("unit_step"), L(5)), L(3)))
    source_a_roles = _normalized_role_window(
        A("a", "role_program_term"), L(0), A("a", "step_count"))
    source_b_roles = _normalized_role_window(
        A("b", "role_program_term"), L(0), A("b", "step_count"))
    source_a_receipts = MapSet(
        N("a", "has_procedure_step"), "source_step",
        A("source_step", "source_receipt_id"))
    source_b_receipts = MapSet(
        N("b", "has_procedure_step"), "source_step",
        A("source_step", "source_receipt_id"))
    source_a_requests = MapSet(
        N("a", "has_procedure_step"), "source_step",
        A("source_step", "source_request_id"))
    source_b_requests = MapSet(
        N("b", "has_procedure_step"), "source_step",
        A("source_step", "source_request_id"))
    witness = PAntiUnifyWitness(Vec(source_a_roles, source_b_roles))
    template = {"type": "IndexAt", "seq": witness, "index": L(0)}
    source_residuals = {"type": "IndexAt", "seq": witness, "index": L(1)}
    existing = Exists(N("agent", "has_procedure_program_family"), "old",
                      Eq(A("old", "source_pair"), pair))
    return rule(
        "pl_propose_procedure_family_from_distinct_verified_models", OFFLINE_AREA, 32,
        "Anti-unify the main role programs of two whole-path or held-out-receipt-qualified procedure versions from distinct source models; retain lineage and an inactive family proposal.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "a"],
         ["agent", "has_procedure_definition", "b"]],
        And(policy_on(), Lt(V("a"), V("b")),
            Eq(A("a", "status"), L("candidate")),
            Eq(A("b", "status"), L("candidate")),
            _eligible_transfer_source("a"),
            _eligible_transfer_source("b"),
            Eq(A("a", "feedback_chain_status"), L("verified")),
            Eq(A("b", "feedback_chain_status"), L("verified")),
            Not(Eq(A("a", "source_model_id"), A("b", "source_model_id"))),
            Not(Eq(A("a", "source_task_id"), A("b", "source_task_id"))),
            Eq(A("a", "step_count"), A("b", "step_count")),
            Eq(source_a_units, source_b_units),
            _measured_profile_coverage("pol", "a"),
            _measured_profile_coverage("pol", "b"),
            Not(Eq(A("a", "program_term"), L(None))),
            Not(Eq(A("b", "program_term"), L(None))),
            Not(Eq(A("a", "role_program_term"), L(None))),
            Not(Eq(A("b", "role_program_term"), L(None))),
            Or(Eq(A("pol", "require_induced_effect_evidence_for_transfer"), L(0.0)),
               And(Eq(Count(N("a", "has_procedure_step")), A("a", "step_count")),
                   Eq(Count(N("b", "has_procedure_step")), A("b", "step_count")),
                   _procedure_induced_step_coverage("a"),
                   _procedure_induced_step_coverage("b"))),
            Not(existing)),
        [["add_node_if_absent", "family", "ProcedureProgramFamily", {
            "family_id": T(StringConcat(L("procedure-family:"),
                                         A("a", "procedure_id"), L(":"),
                                         A("b", "procedure_id"))),
            "status": "witnessed_candidate", "source_pair": T(pair),
            "source_version_ids": T(Vec(A("a", "version_id"),
                                         A("b", "version_id"))),
            "source_evidence_statuses": T(Vec(A("a", "evidence_status"),
                                               A("b", "evidence_status"))),
            "source_feedback_chain_statuses": T(Vec(A("a", "feedback_chain_status"),
                                                      A("b", "feedback_chain_status"))),
            "source_models": T(Vec(A("a", "source_model_id"),
                                   A("b", "source_model_id"))),
            "source_tasks": T(Vec(A("a", "source_task_id"),
                                  A("b", "source_task_id"))),
            "source_goal_ids": T(Vec(A("a", "source_goal_id"),
                                     A("b", "source_goal_id"))),
            "source_goal_state_keys": T(Vec(A("a", "source_goal_state_key"),
                                            A("b", "source_goal_state_key"))),
            "source_goal_outcome_invariant_ids": T(Vec(
                A("a", "source_goal_outcome_invariant_id"),
                A("b", "source_goal_outcome_invariant_id"))),
            "source_trace_step_counts": T(Vec(A("a", "step_count"),
                                               A("b", "step_count"))),
            "source_receipt_ids": T(Vec(source_a_receipts, source_b_receipts)),
            "source_request_ids": T(Vec(source_a_requests, source_b_requests)),
            "program_template": T(template),
            "shared_component": "main_path_role_program_only",
            "revision_extensions_transferred": False,
            "source_residuals": T(source_residuals),
            "witness_count": 2, "step_count": T(A("a", "step_count")),
            "executable": False, "target_verification_required": True,
            "provenance": "receipt_backed_procedure_anti_unification"}],
         ["add_edge", "agent", "has_procedure_program_family", "family", {}],
         ["add_edge", "family", "has_source_procedure", "a", {}],
         ["add_edge", "family", "has_source_procedure", "b", {}]],
        batch=False)


def link_induced_effect_to_procedure_step_rule(branch=False):
    step_edge = "has_recovery_branch_step" if branch else "has_procedure_step"
    step_index_match = (
        And(Eq(A("action", "procedure_branch"), L(True)),
            Eq(A("step", "branch_step_index"),
               A("action", "recovery_branch_cursor")))
        if branch else
        And(Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("step", "step_index"), A("action", "procedure_step_index"))))
    existing = Exists(
        N("step", "supported_by_transition_hypothesis"), "old_hypothesis",
        Eq(V("old_hypothesis"), V("hypothesis")))
    return rule(
        "pl_link_induced_effect_to_" + ("branch" if branch else "main") + "_step",
        OFFLINE_AREA, 35,
        "Link a procedure step to its typed induced effect only after two or more independent receipt-backed observations agree within the same model and frame.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"],
         ["target", step_edge, "step"],
         ["agent", "has_process_induction_hypothesis", "hypothesis"],
         ["hypothesis", "supported_by_transition", "transition"],
         ["transition", "sourced_from_procedure_action", "action"],
         ["action", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"]],
        And(policy_on(),
            Eq(A("hypothesis", "status"), L("candidate")),
            Gte(A("hypothesis", "support_count"), L(2.0)),
            Gte(Count(N("hypothesis", "supported_by_transition")), L(2)),
            Eq(A("hypothesis", "owner_id"), A("target", "owner_id")),
            Eq(A("hypothesis", "model_epoch"), A("target", "model_epoch")),
            Eq(A("hypothesis", "frame_epoch"), A("target", "frame_epoch")),
            Eq(A("transition", "procedure_id"), A("target", "procedure_id")),
            Eq(A("transition", "procedure_version_id"), A("target", "version_id")),
            Eq(A("action", "request_id"), A("transition", "event_id")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("step", "operation_key"), A("transition", "action_kind")),
            Eq(A("step", "precondition_state_key"), A("transition", "before_value")),
            Eq(A("step", "expected_state_key"), A("transition", "after_value")),
            Eq(A("action", "expected_state_key"), A("transition", "after_value")),
            step_index_match,
            Not(existing)),
        [["add_edge", "step", "supported_by_transition_hypothesis", "hypothesis", {}],
         ["add_edge", "step", "has_induced_transition_evidence", "transition", {}]],
        batch=False)


def link_induced_planner_effect_to_procedure_step_rule():
    """Attach pre-procedure planner evidence after its path becomes a procedure."""
    existing = Exists(
        N("step", "supported_by_transition_hypothesis"), "old_hypothesis",
        Eq(V("old_hypothesis"), V("hypothesis")))
    return rule(
        "pl_link_induced_planner_effect_to_main_step", OFFLINE_AREA, 35,
        "Link repeated receipt-backed deliberate-plan effects to the acquired step they produced.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"],
         ["target", "has_procedure_step", "step"],
         ["step", "derived_from_action_request", "action"],
         ["agent", "has_process_induction_hypothesis", "hypothesis"],
         ["hypothesis", "supported_by_transition", "transition"],
         ["transition", "sourced_from_planner_action", "action"],
         ["transition", "observed_in_plan_revision", "revision"]],
        And(policy_on(),
            Eq(A("hypothesis", "status"), L("candidate")),
            Gte(A("hypothesis", "support_count"), L(2.0)),
            Gte(Count(N("hypothesis", "supported_by_transition")), L(2)),
            Eq(A("hypothesis", "owner_id"), A("target", "owner_id")),
            Eq(A("hypothesis", "model_epoch"), A("target", "model_epoch")),
            Eq(A("hypothesis", "frame_epoch"), A("target", "frame_epoch")),
            Eq(A("revision", "owner_id"), A("target", "owner_id")),
            Eq(A("revision", "model_id"), A("target", "source_model_id")),
            Eq(A("action", "request_id"), A("transition", "event_id")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("imagined")),
            Eq(A("action", "action_key"), A("transition", "action_kind")),
            Eq(A("action", "procedure_step_index"), A("step", "step_index")),
            Eq(A("step", "operation_key"), A("transition", "action_kind")),
            Eq(A("step", "precondition_state_key"), A("transition", "before_value")),
            Eq(A("step", "expected_state_key"), A("transition", "after_value")),
            Eq(A("step", "source_request_id"), A("action", "request_id")),
            Eq(A("step", "source_receipt_id"), A("action", "sink_receipt_id")),
            Not(existing)),
        [["add_edge", "step", "supported_by_transition_hypothesis", "hypothesis", {}],
         ["add_edge", "step", "has_induced_transition_evidence", "transition", {}]],
        batch=False)


def attach_matching_induction_support_to_step_rule():
    already = Exists(N("step", "has_induced_transition_evidence"), "old",
                     Eq(V("old"), V("transition")))
    return rule(
        "pl_attach_matching_induction_support_to_step", OFFLINE_AREA, 36,
        "Retain every independent matching observation that supports a step's induced effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"],
         ["target", "has_procedure_step", "step"],
         ["step", "supported_by_transition_hypothesis", "hypothesis"],
         ["hypothesis", "supported_by_transition", "transition"],
         ["transition", "sourced_from_planner_action", "action"]],
        And(policy_on(),
            Eq(A("hypothesis", "status"), L("candidate")),
            Eq(A("hypothesis", "owner_id"), A("target", "owner_id")),
            Eq(A("hypothesis", "model_epoch"), A("target", "model_epoch")),
            Eq(A("hypothesis", "frame_epoch"), A("target", "frame_epoch")),
            Eq(A("transition", "action_kind"), A("step", "operation_key")),
            Eq(A("transition", "before_value"), A("step", "precondition_state_key")),
            Eq(A("transition", "after_value"), A("step", "expected_state_key")),
            Eq(A("action", "action_key"), A("step", "operation_key")),
            Eq(A("action", "procedure_step_index"), A("step", "step_index")),
            Not(already)),
        [["add_edge", "step", "has_induced_transition_evidence", "transition", {}]],
        batch=False)


def retain_family_capability_invariant_evidence_rule():
    """Keep typed outcome evidence reachable after source procedures are pruned."""
    source_invariant_a = IndexAt(
        A("family", "source_goal_outcome_invariant_ids"), L(0))
    source_invariant_b = IndexAt(
        A("family", "source_goal_outcome_invariant_ids"), L(1))
    return rule(
        "pl_retain_typed_capability_invariants_on_procedure_family", OFFLINE_AREA, 34,
        "Retain both typed source invariants on a family only when each source procedure links to a typed invariant matching its grounded outcome ID.",
        [["agent", "has_procedure_program_family", "family"],
         ["family", "has_source_procedure", "source_a"],
         ["family", "has_source_procedure", "source_b"],
         ["source_a", "implements_capability_invariant", "invariant"],
         ["source_b", "implements_capability_invariant", "invariant"]],
        And(Eq(A("family", "status"), L("witnessed_candidate")),
            Not(Eq(V("source_a"), V("source_b"))),
            Eq(A("invariant", "invariant_id"), source_invariant_a),
            Eq(A("invariant", "invariant_id"), source_invariant_b),
            Not(Eq(source_invariant_a, L(None))),
            Eq(source_invariant_a, source_invariant_b)),
        [["add_edge", "family", "witnesses_capability_invariant", "invariant", {}]],
        batch=False)


def procedure_segment_candidate_rule(profile_mode="exact", segment_length=2):
    """Record exact-profile or variable-profile receipt-linked overlaps."""
    generalized = profile_mode == "generalized"
    candidate_type = ("ProcedureProfileSegmentCandidate" if generalized
                      else "ProcedureSegmentCandidate")
    candidate_edge = ("has_procedure_profile_segment_candidate" if generalized
                      else "has_procedure_segment_candidate")
    candidate_name = (f"pl_propose_{profile_mode}_receipt_linked_source_segment_"
                      f"{segment_length}")
    order = 33 + (2 * (segment_length - 2)) + (1 if generalized else 0)
    pair = Vec(A("a", "procedure_id"), A("b", "procedure_id"))
    step_vars_a = [f"a{index}" for index in range(segment_length)]
    step_vars_b = [f"b{index}" for index in range(segment_length)]
    step_pairs = list(zip(step_vars_a, step_vars_b))
    start_a = {"type": "Minus", "a": A(step_vars_a[0], "step_index"), "b": L(1)}
    start_b = {"type": "Minus", "a": A(step_vars_b[0], "step_index"), "b": L(1)}
    length_term = L(segment_length)
    roles_a = _normalized_role_window(A("a", "role_program_term"), start_a, length_term)
    roles_b = _normalized_role_window(A("b", "role_program_term"), start_b, length_term)
    witness = PAntiUnifyWitness(Vec(roles_a, roles_b))
    receipts_a = FilterList(MapSet(N("a", "has_procedure_step"), "source_step",
                                   A("source_step", "source_receipt_id")), "receipt",
                            Not(Eq(V("receipt"), L(None))))
    receipts_b = FilterList(MapSet(N("b", "has_procedure_step"), "source_step",
                                   A("source_step", "source_receipt_id")), "receipt",
                            Not(Eq(V("receipt"), L(None))))
    requests_a = FilterList(MapSet(N("a", "has_procedure_step"), "source_step",
                                   A("source_step", "source_request_id")), "request",
                            Not(Eq(V("request"), L(None))))
    requests_b = FilterList(MapSet(N("b", "has_procedure_step"), "source_step",
                                   A("source_step", "source_request_id")), "request",
                            Not(Eq(V("request"), L(None))))
    exact_profiles = And(*[
        And(Eq(A(left, "effect_duration"), A(right, "effect_duration")),
            Eq(A(left, "required_effort"), A(right, "required_effort")))
        for left, right in step_pairs
    ])
    duration_shape_matches = And(*[
        Eq({"type": "Times", "items": [A(left, "effect_duration"),
                                         A(step_vars_b[0], "effect_duration")]},
           {"type": "Times", "items": [A(right, "effect_duration"),
                                         A(step_vars_a[0], "effect_duration")]})
        for left, right in step_pairs
    ])
    effort_shape_matches = And(*[
        Eq({"type": "Times", "items": [IndexAt(A(left, "required_effort"), L(0)),
                                         IndexAt(A(step_vars_b[0], "required_effort"), L(0))]},
           {"type": "Times", "items": [IndexAt(A(right, "required_effort"), L(0)),
                                         IndexAt(A(step_vars_a[0], "required_effort"), L(0))]})
        for left, right in step_pairs
    ])
    same_units = And(*[Eq(A(left, "intervention_unit"), A(right, "intervention_unit"))
                        for left, right in step_pairs])
    positive_profile = And(*[
        And(Gt(A(left, "effect_duration"), L(0)),
            Gt(IndexAt(A(left, "required_effort"), L(0)), L(0)))
        for left in step_vars_a
    ])
    profile_gate = (And(Not(exact_profiles), duration_shape_matches,
                        effort_shape_matches, positive_profile, same_units)
                    if generalized else And(exact_profiles, same_units))
    match_patterns = [["a", "has_procedure_step", name] for name in step_vars_a]
    match_patterns += [["b", "has_procedure_step", name] for name in step_vars_b]
    adjacency_checks = []
    for index in range(segment_length - 1):
        left_a, right_a = step_vars_a[index:index + 2]
        left_b, right_b = step_vars_b[index:index + 2]
        adjacency_checks.extend([
            Eq(A(right_a, "step_index"),
               {"type": "Plus", "items": [A(left_a, "step_index"), L(1)]}),
            Eq(A(right_b, "step_index"),
               {"type": "Plus", "items": [A(left_b, "step_index"), L(1)]}),
            Eq(A(left_a, "expected_state_key"), A(right_a, "precondition_state_key")),
            Eq(A(left_b, "expected_state_key"), A(right_b, "precondition_state_key")),
        ])
    verified_step_checks = []
    for step_var in [*step_vars_a, *step_vars_b]:
        verified_step_checks.extend([
            Eq(A(step_var, "binding_status"), L("source_local_verified")),
            Not(Eq(A(step_var, "source_request_id"), L(None))),
            Not(Eq(A(step_var, "source_receipt_id"), L(None))),
            _induced_step_gate("pol", step_var),
            _measured_profile_step_gate("pol", step_var),
        ])
    linked_receipt_checks = []
    for step_var in [*step_vars_a, *step_vars_b]:
        action_name = f"verified_action_{step_var}"
        auth_name = f"verified_auth_{step_var}"
        observation_name = f"verified_observation_{step_var}"
        linked_receipt_checks.append(And(
            Eq(Count(N(step_var, "derived_from_action_request")), L(1)),
            Exists(N(step_var, "derived_from_action_request"), action_name,
                   And(Eq(A(action_name, "status"), L("emitted")),
                       Eq(A(action_name, "request_id"), A(step_var, "source_request_id")),
                       Eq(A(action_name, "sink_receipt_id"), A(step_var, "source_receipt_id")),
                       Eq(A(action_name, "source_epoch"), A(step_var, "source_epoch")),
                       Eq(A(action_name, "action_key"), A(step_var, "operation_key")),
                       Eq(A(action_name, "expected_state_key"), A(step_var, "expected_state_key")),
                       Eq(Count(N(action_name, "has_action_authorization")), L(1)),
                       Exists(N(action_name, "has_action_authorization"), auth_name,
                              And(Eq(A(auth_name, "status"), L("consumed")),
                                  Eq(A(auth_name, "request_id"), A(action_name, "request_id")),
                                  Eq(A(auth_name, "action_key"), A(action_name, "action_key")),
                                  Eq(A(auth_name, "sink_route"), A(action_name, "sink_route")),
                                  Eq(A(auth_name, "source_epoch"), A(action_name, "source_epoch")))),
                       Eq(Count(N(action_name, "has_action_observation")), L(1)),
                       Exists(N(action_name, "has_action_observation"), observation_name,
                              And(Eq(A(observation_name, "status"), L("verified")),
                                  Eq(A(observation_name, "action_request_id"),
                                     A(action_name, "request_id")),
                                  Eq(A(observation_name, "sink_receipt_id"),
                                     A(action_name, "sink_receipt_id")),
                                  Eq(A(observation_name, "source_epoch"),
                                     A(action_name, "source_epoch")),
                                  Eq(A(observation_name, "observed_state_key"),
                                     A(step_var, "expected_state_key"))))))))
    lineage_counts = [
        Eq(Count(N("a", "has_procedure_step")), A("a", "step_count")),
        Eq(Count(N("b", "has_procedure_step")), A("b", "step_count")),
        Eq(Count(receipts_a), A("a", "step_count")),
        Eq(Count(receipts_b), A("b", "step_count")),
        Eq(Count(requests_a), A("a", "step_count")),
        Eq(Count(requests_b), A("b", "step_count")),
    ]
    return rule(
        candidate_name, OFFLINE_AREA, order,
        f"Record a verified {segment_length}-step overlap with fixed units and exact or anti-unified duration/effort profiles.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "a"],
         ["agent", "has_procedure_definition", "b"], *match_patterns],
        And(policy_on(), Lt(V("a"), V("b")),
            Eq(A("a", "status"), L("candidate")), Eq(A("b", "status"), L("candidate")),
            _eligible_transfer_source("a"),
            _eligible_transfer_source("b"),
            Eq(A("a", "feedback_chain_status"), L("verified")),
            Eq(A("b", "feedback_chain_status"), L("verified")),
            Not(Eq(A("a", "source_model_id"), A("b", "source_model_id"))),
            Not(Eq(A("a", "source_task_id"), A("b", "source_task_id"))),
            Not(Eq(A("a", "step_count"), A("b", "step_count"))),
            *lineage_counts, *verified_step_checks, *linked_receipt_checks,
            *adjacency_checks, profile_gate,
            Lte(length_term, A("pol", "max_segment_length")),
            Gte(start_a, L(0)), Gte(start_b, L(0)),
            Lt(start_a, A("pol", "max_segment_search_windows")),
            Lt(start_b, A("pol", "max_segment_search_windows")),
            Not(Eq(A("a", "role_program_term"), L(None))),
            Not(Eq(A("b", "role_program_term"), L(None)))),
        [["add_node_if_absent", "segment", candidate_type, {
            "candidate_id": T(StringConcat(L("procedure-segment:"), L(profile_mode),
                                            L(":"), L(segment_length), L(":"),
                                            A("a", "procedure_id"),
                                            L(":"), start_a, L(":"), A("b", "procedure_id"),
                                            L(":"), start_b)),
            "source_pair": T(pair), "source_start_indices": T(Vec(start_a, start_b)),
            "source_version_ids": T(Vec(A("a", "version_id"), A("b", "version_id"))),
            "source_evidence_statuses": T(Vec(A("a", "evidence_status"), A("b", "evidence_status"))),
            "source_feedback_chain_statuses": T(Vec(A("a", "feedback_chain_status"), A("b", "feedback_chain_status"))),
            "source_models": T(Vec(A("a", "source_model_id"), A("b", "source_model_id"))),
            "source_tasks": T(Vec(A("a", "source_task_id"), A("b", "source_task_id"))),
            "source_goal_ids": T(Vec(A("a", "source_goal_id"),
                                     A("b", "source_goal_id"))),
            "source_goal_state_keys": T(Vec(A("a", "source_goal_state_key"),
                                            A("b", "source_goal_state_key"))),
            "source_goal_outcome_invariant_ids": T(Vec(
                A("a", "source_goal_outcome_invariant_id"),
                A("b", "source_goal_outcome_invariant_id"))),
            "source_trace_step_counts": T(Vec(A("a", "step_count"), A("b", "step_count"))),
            "source_receipt_ids": T(Vec(MapSet(N("a", "has_procedure_step"), "source_step", A("source_step", "source_receipt_id")),
                                           MapSet(N("b", "has_procedure_step"), "source_step", A("source_step", "source_receipt_id")))),
            "source_request_ids": T(Vec(MapSet(N("a", "has_procedure_step"), "source_step", A("source_step", "source_request_id")),
                                           MapSet(N("b", "has_procedure_step"), "source_step", A("source_step", "source_request_id")))),
            "source_profile_ranges": T(_source_segment_profile_ranges(step_pairs)),
            "source_profile_shape": T(Vec(
                Vec(*[A(name, "effect_duration") for name in step_vars_a]),
                Vec(*[IndexAt(A(name, "required_effort"), L(0))
                      for name in step_vars_a]))),
            "program_template": T(IndexAt(witness, L(0))),
            "source_residuals": T(IndexAt(witness, L(1))),
            "step_count": segment_length, "profile_mode": profile_mode,
            "status": "witnessed_candidate",
            "provenance": ("variable_profile_receipt_linked_segment" if generalized
                           else "exact_profile_receipt_linked_segment")}],
         ["add_edge", "agent", candidate_edge, "segment", {}],
         ["add_edge", "segment", "has_source_procedure", "a", {}],
         ["add_edge", "segment", "has_source_procedure", "b", {}]], batch=False)


def procedure_family_from_unique_segment_rule(profile_mode="exact"):
    generalized = profile_mode == "generalized"
    candidate_edge = ("has_procedure_profile_segment_candidate" if generalized
                      else "has_procedure_segment_candidate")
    family_order = 43 if generalized else 42
    pair = A("candidate", "source_pair")
    siblings = FilterList(N("agent", candidate_edge), "sibling",
                          Eq(A("sibling", "source_pair"), pair))
    same_length = FilterList(siblings, "same_length_candidate",
                             Eq(A("same_length_candidate", "step_count"),
                                A("candidate", "step_count")))
    longer = FilterList(siblings, "longer_candidate",
                        Gt(A("longer_candidate", "step_count"),
                           A("candidate", "step_count")))
    exact_candidates = FilterList(N("agent", "has_procedure_segment_candidate"), "exact",
                                  Eq(A("exact", "source_pair"), pair))
    existing = Exists(N("agent", "has_procedure_program_family"), "old",
                      Eq(A("old", "source_pair"), pair))
    return rule(
        ("pl_mint_family_from_unique_variable_profile_segment" if generalized else
         "pl_mint_family_from_unique_shared_source_segment"), OFFLINE_AREA, family_order,
        ("Promote a variable-profile segment only when it is the unique longest compatible overlap and "
         "no exact-profile overlap exists for the source pair; retain it inactive." if generalized else
         "Promote the unique longest exact-profile overlap for the source pair; retain it as an inactive family proposal."),
        [["agent", candidate_edge, "candidate"],
         ["candidate", "has_source_procedure", "a"],
         ["candidate", "has_source_procedure", "b"]],
        And(Eq(A("candidate", "status"), L("witnessed_candidate")),
            Eq(A("candidate", "profile_mode"), L(profile_mode)),
            Eq(Count(same_length), L(1)), Eq(Count(longer), L(0)),
            *( [Eq(Count(exact_candidates), L(0))] if generalized else [] ),
            Not(existing)),
        [["add_node_if_absent", "family", "ProcedureProgramFamily", {
            "family_id": T(StringConcat(L("procedure-family-segment:"),
                                         IndexAt(pair, L(0)), L(":"), IndexAt(pair, L(1)))),
            "status": "witnessed_candidate", "source_pair": T(pair),
            "source_version_ids": T(A("candidate", "source_version_ids")),
            "source_evidence_statuses": T(A("candidate", "source_evidence_statuses")),
            "source_feedback_chain_statuses": T(A("candidate", "source_feedback_chain_statuses")),
            "source_models": T(A("candidate", "source_models")),
            "source_tasks": T(A("candidate", "source_tasks")),
            "source_goal_ids": T(A("candidate", "source_goal_ids")),
            "source_goal_state_keys": T(A("candidate", "source_goal_state_keys")),
            "source_goal_outcome_invariant_ids": T(
                A("candidate", "source_goal_outcome_invariant_ids")),
            "source_trace_step_counts": T(A("candidate", "source_trace_step_counts")),
            "source_receipt_ids": T(A("candidate", "source_receipt_ids")),
            "source_request_ids": T(A("candidate", "source_request_ids")),
            "source_profile_ranges": T(A("candidate", "source_profile_ranges")),
            "source_profile_shape": T(A("candidate", "source_profile_shape")),
            "profile_mode": profile_mode,
            "program_template": T(A("candidate", "program_template")),
            "source_residuals": T(A("candidate", "source_residuals")),
            "step_count": T(A("candidate", "step_count")), "witness_count": 2,
            "shared_component": ("verified_contiguous_segment_variable_profile" if generalized
                                 else "verified_contiguous_segment"),
            "revision_extensions_transferred": False, "executable": False,
            "target_verification_required": True, "provenance": "unique_exact_profile_source_segment"}],
         ["add_edge", "agent", "has_procedure_program_family", "family", {}],
         ["add_edge", "family", "has_source_procedure", "a", {}],
         ["add_edge", "family", "has_source_procedure", "b", {}]], batch=False)


def _normalized_role_window(role_program, start, length):
    """Rebase a contiguous role window to local indices and an open entry."""
    window = {
        "type": "Slice", "seq": role_program, "start": start,
        "stop": {"type": "Plus", "items": [start, length]},
    }
    step = V("family_window_step")
    index = V("family_window_index")
    last_index = {"type": "Minus", "a": length, "b": L(1)}
    previous_matches = Or(
        Eq(index, L(0)),
        IndexAt(IndexAt(step, L(7)), L(1)),
    )
    normalized_step = Vec(
        L("step"), index,
        IndexAt(step, L(2)),
        IfThenElse(Eq(index, L(0)), Vec(L("input_state"), L("external_entry")),
                   IndexAt(step, L(3))),
        IfThenElse(Eq(index, last_index), Vec(L("effect_state"), L("external_exit")),
                   IndexAt(step, L(4))),
        IndexAt(step, L(5)),
        Vec(L("input_from_previous_receipt"), Gt(index, L(0))),
        Vec(L("previous_effect_matches_input"), previous_matches),
        IndexAt(step, L(8)),
    )
    return IndexedMap(window, "family_window_step", "family_window_index",
                      normalized_step)


def _numeric_bounds(left, right):
    return Vec(IfThenElse(Lte(left, right), left, right),
               IfThenElse(Lte(left, right), right, left))


def _source_segment_profile_ranges(step_pairs):
    """Retain inclusive duration/effort ranges and fixed units per role."""
    return Vec(*[
        Vec(_numeric_bounds(A(left, "effect_duration"), A(right, "effect_duration")),
            _numeric_bounds(IndexAt(A(left, "required_effort"), L(0)),
                            IndexAt(A(right, "required_effort"), L(0))),
            A(left, "intervention_unit"))
        for left, right in step_pairs
    ])


def _family_segment_profile_bounds_match(family, matched_roles):
    positions = IndexedMap(matched_roles, "bounded_role_step", "bounded_role_index",
                           V("bounded_role_index"))
    index = V("bounded_profile_index")
    role_step = IndexAt(matched_roles, index)
    role_profile = IndexAt(role_step, L(5))
    duration = IndexAt(IndexAt(role_profile, L(1)), L(1))
    effort = IndexAt(IndexAt(IndexAt(role_profile, L(2)), L(1)), L(0))
    unit = IndexAt(IndexAt(role_profile, L(3)), L(1))
    bounds = IndexAt(A(family, "source_profile_ranges"), index)
    duration_bounds = IndexAt(bounds, L(0))
    effort_bounds = IndexAt(bounds, L(1))
    compatible = And(Gte(duration, IndexAt(duration_bounds, L(0))),
                     Lte(duration, IndexAt(duration_bounds, L(1))),
                     Gte(effort, IndexAt(effort_bounds, L(0))),
                     Lte(effort, IndexAt(effort_bounds, L(1))),
                     Eq(unit, IndexAt(bounds, L(2))))
    matching = FilterList(positions, "bounded_profile_index", compatible)
    shape = A(family, "source_profile_shape")
    source_durations = IndexAt(shape, L(0))
    source_efforts = IndexAt(shape, L(1))
    first_profile = IndexAt(IndexAt(matched_roles, L(0)), L(5))
    first_duration = IndexAt(IndexAt(first_profile, L(1)), L(1))
    first_effort = IndexAt(IndexAt(IndexAt(first_profile, L(2)), L(1)), L(0))
    shape_positions = IndexedMap(matched_roles, "shape_role", "shape_index",
                                 V("shape_index"))
    shape_index = V("profile_shape_index")
    shape_profile = IndexAt(IndexAt(matched_roles, shape_index), L(5))
    target_duration = IndexAt(IndexAt(shape_profile, L(1)), L(1))
    target_effort = IndexAt(IndexAt(IndexAt(shape_profile, L(2)), L(1)), L(0))
    relative_shape_matches = And(
        Eq({"type": "Times", "items": [target_duration,
                                         IndexAt(source_durations, L(0))]},
           {"type": "Times", "items": [first_duration,
                                         IndexAt(source_durations, shape_index)]}),
        Eq({"type": "Times", "items": [target_effort,
                                         IndexAt(source_efforts, L(0))]},
           {"type": "Times", "items": [first_effort,
                                         IndexAt(source_efforts, shape_index)]}))
    shape_matches = FilterList(shape_positions, "profile_shape_index",
                               relative_shape_matches)
    return And(Eq(Count(matching), A(family, "step_count")),
               Eq(Count(shape_matches), A(family, "step_count")))


def _recovery_branch_role(step):
    return Vec(L("guarded_branch"), A(step, "branch_step_index"),
               Vec(L("action"), A(step, "operation_key")),
               Vec(L("guard_state"), A(step, "precondition_state_key")),
               Vec(L("resume_state"), A(step, "expected_state_key")),
               Vec(L("profile"), A(step, "effect_duration"),
                   A(step, "required_effort"), A(step, "intervention_unit")),
               Vec(L("guard_differs_from_nominal"), L(True)),
               Vec(L("resume_rejoins_main_path"), L(True)))


def _branch_receipt_conditions(evidence, action, authorization, observation, step):
    """Require a branch-context record to resolve to its native G3 receipt."""
    return (
        Eq(A(evidence, "status"), L("receipt_verified_step_success")),
        Eq(A(action, "status"), L("emitted")),
        Eq(A(action, "action_key"), A(step, "operation_key")),
        Eq(A(action, "task_context_id"), A(evidence, "task_context_id")),
        Eq(A(action, "precondition_state_key"), A(step, "precondition_state_key")),
        Eq(A(action, "expected_state_key"), A(step, "expected_state_key")),
        Eq(A(action, "sink_receipt_id"), A(observation, "sink_receipt_id")),
        Eq(A(authorization, "status"), L("consumed")),
        Eq(A(authorization, "request_id"), A(action, "request_id")),
        Eq(A(authorization, "action_key"), A(action, "action_key")),
        Eq(A(authorization, "sink_route"), A(action, "sink_route")),
        Eq(A(authorization, "source_epoch"), A(action, "source_epoch")),
        Eq(A(observation, "status"), L("verified")),
        Eq(A(observation, "action_request_id"), A(action, "request_id")),
        Eq(A(observation, "sink_receipt_id"), A(action, "sink_receipt_id")),
        Eq(A(observation, "source_epoch"), A(action, "source_epoch")),
        Eq(A(observation, "observed_state_key"), A(step, "expected_state_key")),
        Not(Eq(A(evidence, "task_context_id"), L(None))),
        Not(Eq(A(action, "request_id"), L(None))),
        Not(Eq(A(action, "sink_receipt_id"), L(None))),
    )


def _branch_context_has_native_receipt(procedure, branch, context, suffix):
    """Require one branch position's fresh-context evidence to resolve to G3."""
    evidence = f"{suffix}_branch_evidence"
    action = f"{suffix}_branch_action"
    authorization = f"{suffix}_branch_authorization"
    observation = f"{suffix}_branch_observation"
    return Exists(
        N(branch, "has_revision_step_evidence"), evidence,
        And(Eq(A(evidence, "task_context_id"), context),
            Eq(A(evidence, "evidence_role"), L("recovery_branch")),
            Eq(A(evidence, "procedure_version_id"), A(procedure, "version_id")),
            Eq(A(evidence, "revision_step_index"),
               A(procedure, "recovery_branch_step_index")),
            Eq(A(evidence, "branch_program_index"),
               A(branch, "branch_step_index")),
            Exists(
                N(evidence, "has_step_action_request"), action,
                And(Exists(
                    N(action, "has_action_authorization"), authorization,
                    Exists(
                        N(action, "has_procedure_action_observation"), observation,
                        And(*_branch_receipt_conditions(
                            evidence, action, authorization, observation, branch))))))))


def _all_branch_positions_have_context_receipts(procedure, evaluation, slot, suffix):
    context = IndexAt(A(evaluation, "target_context_pair"), L(slot))
    branch_var = f"{suffix}_covered_branch"
    covered = FilterList(
        N(procedure, "has_recovery_branch_step"), branch_var,
        _branch_context_has_native_receipt(
            procedure, branch_var, context, f"{suffix}_{slot}"))
    return Eq(Count(covered), Count(N(procedure, "has_recovery_branch_step")))


def _branch_source_receipt_anchor(step, action_a, action_b):
    """Tie the step's stored lineage to one of its independently checked contexts."""
    def matches(action):
        return And(Eq(A(action, "request_id"), A(step, "source_request_id")),
                   Eq(A(action, "sink_receipt_id"), A(step, "source_receipt_id")),
                   Eq(A(action, "source_epoch"), A(step, "source_epoch")))
    return Or(matches(action_a), matches(action_b))


def _branch_version_kind_ok(procedure, branch):
    inherited_parent_branch = Exists(
        N(procedure, "revises_procedure"), "simplified_parent",
        And(Eq(A("simplified_parent", "revision_kind"),
               L("expand_guarded_recovery_branch")),
            Exists(N(branch, "inherited_from_parent_step"), "inherited_branch",
                   Exists(N("simplified_parent", "has_recovery_branch_step"),
                          "parent_branch",
                          Eq(V("inherited_branch"), V("parent_branch"))))))
    return Or(
        And(Eq(A(procedure, "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A(branch, "provenance"),
               L("guarded_expansion_branch_two_context_native_receipts"))),
        And(Eq(A(procedure, "revision_kind"), L("simplify_remove_step")),
            inherited_parent_branch,
            Eq(A(branch, "provenance"),
               L("simplified_parent_branch_two_context_native_receipts"))))


def _branch_target_version_kind_ok(procedure, branch):
    return Or(Eq(A(procedure, "revision_kind"), L("expand_guarded_recovery_branch")),
              _branch_version_kind_ok(procedure, branch))


def procedure_branch_family_rule():
    """Anti-unify verified guarded recovery branches while retaining their causal role."""
    pair = Vec(A("a", "procedure_id"), A("b", "procedure_id"))
    family_id = StringConcat(L("procedure-branch-family:"),
                             A("a", "procedure_id"), L(":"),
                             A("b", "procedure_id"), L(":"),
                             ToJsonString(A("branch_a", "branch_step_index")))
    role_a = _recovery_branch_role("branch_a")
    role_b = _recovery_branch_role("branch_b")
    witness = PAntiUnifyWitness(Vec(role_a, role_b))
    source_a_next = IndexAt(
        A("a", "program_term"),
        {"type": "Plus", "items": [A("a", "recovery_branch_step_index"), L(1)]})
    source_b_next = IndexAt(
        A("b", "program_term"),
        {"type": "Plus", "items": [A("b", "recovery_branch_step_index"), L(1)]})
    existing = Exists(N("agent", "has_procedure_branch_program_family"), "old",
                      Eq(A("old", "family_id"), family_id))
    branch_index = A("branch_a", "branch_step_index")
    source_a_branch_count = Count(N("a", "has_recovery_branch_step"))
    source_b_branch_count = Count(N("b", "has_recovery_branch_step"))
    branch_last_index = {"type": "Minus",
                         "a": source_a_branch_count,
                         "b": L(1)}
    source_a_term_step = IndexAt(A("a", "recovery_branch_program_term"), branch_index)
    source_b_term_step = IndexAt(A("b", "recovery_branch_program_term"), branch_index)
    def branch_steps_with_context(procedure, evidence):
        return FilterList(
            N(procedure, "has_recovery_branch_step"), "context_covered_branch",
            Exists(N("context_covered_branch", "has_revision_step_evidence"),
                   "context_covered_evidence",
                   Eq(A("context_covered_evidence", "task_context_id"),
                      A(evidence, "task_context_id"))))
    source_a_context_1_steps = branch_steps_with_context("a", "evidence_a1")
    source_a_context_2_steps = branch_steps_with_context("a", "evidence_a2")
    source_b_context_1_steps = branch_steps_with_context("b", "evidence_b1")
    source_b_context_2_steps = branch_steps_with_context("b", "evidence_b2")
    return rule(
        "pl_form_guarded_branch_family_from_distinct_verified_revisions", OFFLINE_AREA, 53,
        "Form an inactive branch family only from two distinct-model held-out revisions whose guarded recovery operation resumes the nominal main path and has two receipt-linked native branch contexts.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "a"],
         ["agent", "has_procedure_definition", "b"],
         ["a", "has_recovery_branch_step", "branch_a"],
         ["b", "has_recovery_branch_step", "branch_b"],
         ["branch_a", "has_revision_step_evidence", "evidence_a1"],
         ["branch_a", "has_revision_step_evidence", "evidence_a2"],
         ["branch_b", "has_revision_step_evidence", "evidence_b1"],
         ["branch_b", "has_revision_step_evidence", "evidence_b2"],
         ["evidence_a1", "has_step_action_request", "action_a1"],
         ["evidence_a2", "has_step_action_request", "action_a2"],
         ["evidence_b1", "has_step_action_request", "action_b1"],
         ["evidence_b2", "has_step_action_request", "action_b2"],
         ["action_a1", "has_action_authorization", "auth_a1"],
         ["action_a2", "has_action_authorization", "auth_a2"],
         ["action_b1", "has_action_authorization", "auth_b1"],
         ["action_b2", "has_action_authorization", "auth_b2"],
         ["action_a1", "has_procedure_action_observation", "observation_a1"],
         ["action_a2", "has_procedure_action_observation", "observation_a2"],
         ["action_b1", "has_procedure_action_observation", "observation_b1"],
         ["action_b2", "has_procedure_action_observation", "observation_b2"]],
        And(policy_on(), Eq(A("pol", "branch_transfer_enabled"), L(1.0)),
            Lt(V("a"), V("b")),
            _branch_version_kind_ok("a", "branch_a"),
            _branch_version_kind_ok("b", "branch_b"),
            Eq(A("a", "evidence_status"), L("revision_held_out_receipts_verified")),
            Eq(A("b", "evidence_status"), L("revision_held_out_receipts_verified")),
            Eq(A("a", "feedback_chain_status"), L("verified")),
            Eq(A("b", "feedback_chain_status"), L("verified")),
            Eq(A("a", "transfer_partition_role"), L("source_witness")),
            Eq(A("b", "transfer_partition_role"), L("source_witness")),
            Not(Eq(A("a", "source_model_id"), A("b", "source_model_id"))),
            Not(Eq(A("a", "source_task_id"), A("b", "source_task_id"))),
            Eq(A("branch_a", "binding_status"), L("source_local_verified")),
            Eq(A("branch_b", "binding_status"), L("source_local_verified")),
            Gt(source_a_branch_count, L(0)), Gt(source_b_branch_count, L(0)),
            Eq(source_a_branch_count, source_b_branch_count),
            IfThenElse(Gt(Count(A("a", "recovery_branch_program_term")), L(0)),
                       Eq(Count(A("a", "recovery_branch_program_term")),
                          source_a_branch_count), Eq(source_a_branch_count, L(1))),
            IfThenElse(Gt(Count(A("b", "recovery_branch_program_term")), L(0)),
                       Eq(Count(A("b", "recovery_branch_program_term")),
                          source_b_branch_count), Eq(source_b_branch_count, L(1))),
            Eq(A("branch_a", "branch_step_index"),
               A("branch_b", "branch_step_index")),
            IfThenElse(Gt(Count(A("a", "recovery_branch_program_term")), L(0)),
                       And(Eq(A("branch_a", "branch_step_index"),
                              _step_field(source_a_term_step, 1)),
                           Eq(A("branch_a", "operation_key"),
                              _step_field(source_a_term_step, 2)),
                           Eq(A("branch_a", "precondition_state_key"),
                              _step_field(source_a_term_step, 3)),
                           Eq(A("branch_a", "expected_state_key"),
                              _step_field(source_a_term_step, 4))), L(True)),
            IfThenElse(Gt(Count(A("b", "recovery_branch_program_term")), L(0)),
                       And(Eq(A("branch_b", "branch_step_index"),
                              _step_field(source_b_term_step, 1)),
                           Eq(A("branch_b", "operation_key"),
                              _step_field(source_b_term_step, 2)),
                           Eq(A("branch_b", "precondition_state_key"),
                              _step_field(source_b_term_step, 3)),
                           Eq(A("branch_b", "expected_state_key"),
                              _step_field(source_b_term_step, 4))), L(True)),
            Gte(Count(N("branch_a", "has_revision_step_evidence")), L(2)),
            Gte(Count(N("branch_b", "has_revision_step_evidence")), L(2)),
            Not(Eq(A("evidence_a1", "task_context_id"), A("evidence_a2", "task_context_id"))),
            Not(Eq(A("evidence_b1", "task_context_id"), A("evidence_b2", "task_context_id"))),
            Lt(A("evidence_a1", "task_context_id"),
               A("evidence_a2", "task_context_id")),
            Lt(A("evidence_b1", "task_context_id"),
               A("evidence_b2", "task_context_id")),
            Eq(Count(source_a_context_1_steps), source_a_branch_count),
            Eq(Count(source_a_context_2_steps), source_a_branch_count),
            Eq(Count(source_b_context_1_steps), source_b_branch_count),
            Eq(Count(source_b_context_2_steps), source_b_branch_count),
            Eq(A("evidence_a1", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_a2", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_b1", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_b2", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_a1", "procedure_version_id"), A("a", "version_id")),
            Eq(A("evidence_a2", "procedure_version_id"), A("a", "version_id")),
            Eq(A("evidence_b1", "procedure_version_id"), A("b", "version_id")),
            Eq(A("evidence_b2", "procedure_version_id"), A("b", "version_id")),
            Eq(A("evidence_a1", "revision_step_index"), A("a", "recovery_branch_step_index")),
            Eq(A("evidence_a2", "revision_step_index"), A("a", "recovery_branch_step_index")),
            Eq(A("evidence_b1", "revision_step_index"), A("b", "recovery_branch_step_index")),
            Eq(A("evidence_b2", "revision_step_index"), A("b", "recovery_branch_step_index")),
            Eq(A("evidence_a1", "branch_program_index"), A("branch_a", "branch_step_index")),
            Eq(A("evidence_a2", "branch_program_index"), A("branch_a", "branch_step_index")),
            Eq(A("evidence_b1", "branch_program_index"), A("branch_b", "branch_step_index")),
            Eq(A("evidence_b2", "branch_program_index"), A("branch_b", "branch_step_index")),
            IfThenElse(
                Not(Eq(A("a", "source_witness_evaluation_id"), L(None))),
                Eq(Vec(A("evidence_a1", "task_context_id"),
                       A("evidence_a2", "task_context_id")),
                   A("a", "source_witness_context_pair")), L(True)),
            IfThenElse(
                Not(Eq(A("b", "source_witness_evaluation_id"), L(None))),
                Eq(Vec(A("evidence_b1", "task_context_id"),
                       A("evidence_b2", "task_context_id")),
                   A("b", "source_witness_context_pair")), L(True)),
            IfThenElse(Eq(branch_index, L(0)),
                       Eq(A("branch_a", "precondition_state_key"),
                          A("a", "recovery_branch_guard_state")), L(True)),
            IfThenElse(Eq(branch_index, L(0)),
                       Eq(A("branch_b", "precondition_state_key"),
                          A("b", "recovery_branch_guard_state")), L(True)),
            Not(Eq(A("branch_a", "precondition_state_key"), A("branch_a", "expected_state_key"))),
            Not(Eq(A("branch_b", "precondition_state_key"), A("branch_b", "expected_state_key"))),
            IfThenElse(Eq(branch_index, branch_last_index),
                       Eq(A("branch_a", "expected_state_key"),
                          A("a", "recovery_branch_resume_state")), L(True)),
            IfThenElse(Eq(branch_index, branch_last_index),
                       Eq(A("branch_b", "expected_state_key"),
                          A("b", "recovery_branch_resume_state")), L(True)),
            IfThenElse(Eq(branch_index, branch_last_index),
                       Eq(A("a", "recovery_branch_resume_state"),
                          _step_field(source_a_next, 3)), L(True)),
            IfThenElse(Eq(branch_index, branch_last_index),
                       Eq(A("b", "recovery_branch_resume_state"),
                          _step_field(source_b_next, 3)), L(True)),
            Eq(A("branch_a", "required_effort"), A("branch_b", "required_effort")),
            Eq(A("branch_a", "intervention_unit"), A("branch_b", "intervention_unit")),
            Not(Eq(A("action_a1", "request_id"), A("action_a2", "request_id"))),
            Not(Eq(A("action_a1", "sink_receipt_id"), A("action_a2", "sink_receipt_id"))),
            Not(Eq(A("action_b1", "request_id"), A("action_b2", "request_id"))),
            Not(Eq(A("action_b1", "sink_receipt_id"), A("action_b2", "sink_receipt_id"))),
            _branch_source_receipt_anchor("branch_a", "action_a1", "action_a2"),
            _branch_source_receipt_anchor("branch_b", "action_b1", "action_b2"),
            *_branch_receipt_conditions("evidence_a1", "action_a1", "auth_a1", "observation_a1", "branch_a"),
            *_branch_receipt_conditions("evidence_a2", "action_a2", "auth_a2", "observation_a2", "branch_a"),
            *_branch_receipt_conditions("evidence_b1", "action_b1", "auth_b1", "observation_b1", "branch_b"),
            *_branch_receipt_conditions("evidence_b2", "action_b2", "auth_b2", "observation_b2", "branch_b"),
            _authority_scope_branch_gate("pol", "branch_a", "evidence_a1", "action_a1", "auth_a1"),
            _authority_scope_branch_gate("pol", "branch_a", "evidence_a2", "action_a2", "auth_a2"),
            _authority_scope_branch_gate("pol", "branch_b", "evidence_b1", "action_b1", "auth_b1"),
            _authority_scope_branch_gate("pol", "branch_b", "evidence_b2", "action_b2", "auth_b2"),
            Not(existing)),
        [["add_node_if_absent", "family", "ProcedureBranchProgramFamily", {
            "family_id": T(family_id),
            "source_pair": T(pair),
            "source_version_ids": T(Vec(A("a", "version_id"), A("b", "version_id"))),
            "source_models": T(Vec(A("a", "source_model_id"), A("b", "source_model_id"))),
            "source_tasks": T(Vec(A("a", "source_task_id"), A("b", "source_task_id"))),
            "source_goal_ids": T(Vec(A("a", "source_goal_id"),
                                     A("b", "source_goal_id"))),
            "source_goal_state_keys": T(Vec(A("a", "source_goal_state_key"),
                                            A("b", "source_goal_state_key"))),
            "source_goal_outcome_invariant_ids": T(Vec(
                A("a", "source_goal_outcome_invariant_id"),
                A("b", "source_goal_outcome_invariant_id"))),
            "source_branch_receipt_ids": T(Vec(A("branch_a", "source_receipt_id"),
                                                  A("branch_b", "source_receipt_id"))),
            "source_branch_request_ids": T(Vec(A("branch_a", "source_request_id"),
                                                  A("branch_b", "source_request_id"))),
            "source_branch_evidence_context_pairs": T(Vec(
                Vec(A("evidence_a1", "task_context_id"),
                    A("evidence_a2", "task_context_id")),
                Vec(A("evidence_b1", "task_context_id"),
                    A("evidence_b2", "task_context_id")))),
            "branch_index": T(A("branch_a", "branch_step_index")),
            "branch_count": T(source_a_branch_count),
            "branch_duration_bounds": T(_numeric_bounds(
                A("branch_a", "effect_duration"), A("branch_b", "effect_duration"))),
            "branch_profile": T(Vec(A("branch_a", "required_effort"),
                                     A("branch_a", "intervention_unit"))),
            "branch_template": T(IndexAt(witness, L(0))),
            "source_residuals": T(IndexAt(witness, L(1))),
            "shared_component": "guarded_branch_step_with_nominal_resume",
            "witness_count": 2, "status": "witnessed_candidate",
            "executable": False, "provenance": "two_model_native_guarded_branch_witness"}],
         ["add_edge", "agent", "has_procedure_branch_program_family", "family", {}],
         ["add_edge", "family", "has_source_procedure", "a", {}],
         ["add_edge", "family", "has_source_procedure", "b", {}]],
        batch=False)


def retain_branch_family_capability_invariant_evidence_rule():
    source_invariant_a = IndexAt(
        A("family", "source_goal_outcome_invariant_ids"), L(0))
    source_invariant_b = IndexAt(
        A("family", "source_goal_outcome_invariant_ids"), L(1))
    return rule(
        "pl_retain_shared_typed_invariant_on_branch_family", OFFLINE_AREA, 55,
        "Retain a branch family's shared typed goal invariant only when both source revisions link to the same invariant node.",
        [["agent", "has_procedure_branch_program_family", "family"],
         ["family", "has_source_procedure", "source_a"],
         ["family", "has_source_procedure", "source_b"],
         ["source_a", "implements_capability_invariant", "invariant"],
         ["source_b", "implements_capability_invariant", "invariant"]],
        And(Eq(A("family", "status"), L("witnessed_candidate")),
            Not(Eq(V("source_a"), V("source_b"))),
            Not(Eq(A("source_a", "source_model_id"),
                   A("source_b", "source_model_id"))),
            Eq(A("invariant", "invariant_id"), source_invariant_a),
            Eq(A("invariant", "invariant_id"), source_invariant_b),
            Not(Eq(source_invariant_a, L(None))),
            Eq(source_invariant_a, source_invariant_b)),
        [["add_edge", "family", "witnesses_capability_invariant", "invariant", {}]],
        batch=False)


def inherit_source_revision_capability_evidence_rule():
    already_implements = Exists(
        N("revision", "implements_capability_invariant"), "existing_invariant",
        Eq(V("existing_invariant"), V("invariant")))
    already_derives = Exists(
        N("revision", "derived_from_capability_outcome"), "existing_outcome",
        Exists(N("existing_outcome", "preserves_capability_invariant"),
               "existing_outcome_invariant",
               Eq(V("existing_outcome_invariant"), V("invariant"))))
    return rule(
        "pl_inherit_typed_outcome_on_source_revision", OFFLINE_AREA, 52,
        "Preserve a source procedure's typed capability outcome on its receipt-verified revision so cross-domain families can retain the causal invariant.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "revision"],
         ["revision", "revises_procedure", "parent"],
         ["parent", "implements_capability_invariant", "invariant"],
         ["parent", "derived_from_capability_outcome", "outcome"],
         ["outcome", "preserves_capability_invariant", "invariant"]],
        And(policy_on(),
            Eq(A("revision", "status"), L("candidate")),
            Eq(A("revision", "transfer_partition_role"), L("source_witness")),
            Eq(A("revision", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Not(already_implements), Not(already_derives)),
        [["add_edge", "revision", "implements_capability_invariant", "invariant", {}],
         ["add_edge", "revision", "derived_from_capability_outcome", "outcome", {}],
         ["set_attr", "revision", "source_goal_outcome_invariant_id",
          T(A("invariant", "invariant_id"))]],
        batch=False)


def align_target_to_branch_family_rule():
    target_main_step = IndexAt(A("target", "program_term"),
                               A("target", "recovery_branch_step_index"))
    target_next = IndexAt(
        A("target", "program_term"),
        {"type": "Plus", "items": [A("target", "recovery_branch_step_index"), L(1)]})
    existing = Exists(N("agent", "has_procedure_branch_program_binding"), "old",
                      And(Eq(A("old", "family_id"), A("family", "family_id")),
                          Eq(A("old", "target_procedure_id"), A("target", "procedure_id"))))
    target_branch_context = A("target_evidence_a", "task_context_id")
    target_steps_in_context = FilterList(
        N("target", "has_recovery_branch_step"), "covered_target_branch",
        Exists(N("covered_target_branch", "has_revision_step_evidence"),
               "covered_target_evidence",
               Eq(A("covered_target_evidence", "task_context_id"),
                  target_branch_context)))
    target_branch_term_step = IndexAt(
        A("target", "recovery_branch_program_term"), A("family", "branch_index"))
    target_branch_last_index = {"type": "Minus",
                                "a": Count(A("target", "recovery_branch_program_term")),
                                "b": L(1)}
    local_grounded_outcome = Exists(
        N("target", "derived_from_capability_outcome"), "target_outcome",
        Exists(
            N("target_outcome", "preserves_capability_invariant"),
            "target_outcome_invariant",
            Eq(V("target_outcome_invariant"), V("family_invariant"))))
    inherited_grounded_outcome = Exists(
        N("target", "revises_procedure"), "outcome_parent",
        Exists(
            N("outcome_parent", "derived_from_capability_outcome"),
            "inherited_outcome",
            Exists(
                N("inherited_outcome", "preserves_capability_invariant"),
                "inherited_outcome_invariant",
                Eq(V("inherited_outcome_invariant"), V("family_invariant")))))
    local_typed_invariant = Exists(
        N("target", "implements_capability_invariant"), "target_invariant",
        Eq(V("target_invariant"), V("family_invariant")))
    inherited_typed_invariant = Exists(
        N("target", "revises_procedure"), "invariant_parent",
        Exists(
            N("invariant_parent", "implements_capability_invariant"),
            "parent_invariant",
            Eq(V("parent_invariant"), V("family_invariant"))))
    shared_outcome = Exists(
        N("family", "witnesses_capability_invariant"), "family_invariant",
        And(Or(local_typed_invariant, inherited_typed_invariant),
            Or(local_grounded_outcome, inherited_grounded_outcome)))
    return rule(
        "pl_align_heldout_target_branch_to_cross_domain_family", OFFLINE_AREA, 54,
        "Qualify a target recovery branch to a cross-domain family only when two source models provide repeated guard-to-resume witnesses and one target context independently verifies the local action and effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_branch_program_family", "family"],
         ["agent", "has_procedure_definition", "target"],
         ["target", "has_recovery_branch_step", "target_branch"],
         ["target_branch", "has_revision_step_evidence", "target_evidence_a"],
         ["target_evidence_a", "has_step_action_request", "target_action_a"],
         ["target_action_a", "has_action_authorization", "target_auth_a"],
         ["target_action_a", "has_procedure_action_observation", "target_observation_a"]],
        And(policy_on(), Eq(A("pol", "branch_transfer_enabled"), L(1.0)),
            Or(Eq(A("pol", "require_shared_capability_invariant_for_transfer"),
                  L(0.0)), shared_outcome),
            Eq(A("family", "status"), L("witnessed_candidate")),
            _branch_target_version_kind_ok("target", "target_branch"),
            Eq(A("target", "evidence_status"), L("revision_held_out_receipts_verified")),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            Eq(A("target", "transfer_partition_role"), L("target_held_out")),
            Not(Eq(A("target", "source_model_id"), IndexAt(A("family", "source_models"), L(0)))),
            Not(Eq(A("target", "source_model_id"), IndexAt(A("family", "source_models"), L(1)))),
            Eq(A("target_branch", "branch_step_index"), A("family", "branch_index")),
            Eq(Count(N("target", "has_recovery_branch_step")),
               Count(A("target", "recovery_branch_program_term"))),
            Gt(Count(N("target_branch", "has_revision_step_evidence")), L(0)),
            Eq(A("family", "branch_count"),
               Count(A("target", "recovery_branch_program_term"))),
            Eq(A("target_branch", "operation_key"),
               _step_field(target_branch_term_step, 2)),
            Eq(A("target_branch", "precondition_state_key"),
               _step_field(target_branch_term_step, 3)),
            Eq(A("target_branch", "expected_state_key"),
               _step_field(target_branch_term_step, 4)),
            Eq(Count(target_steps_in_context),
               Count(N("target", "has_recovery_branch_step"))),
            Eq(A("target_evidence_a", "evidence_role"), L("recovery_branch")),
            Eq(A("target_evidence_a", "procedure_version_id"), A("target", "version_id")),
            Eq(A("target_evidence_a", "revision_step_index"),
               A("target", "recovery_branch_step_index")),
            Eq(A("target_evidence_a", "branch_program_index"),
               A("target_branch", "branch_step_index")),
            _branch_source_receipt_anchor("target_branch", "target_action_a", "target_action_a"),
            Gte(A("target_branch", "effect_duration"),
                IndexAt(A("family", "branch_duration_bounds"), L(0))),
            Lte(A("target_branch", "effect_duration"),
                IndexAt(A("family", "branch_duration_bounds"), L(1))),
            Eq(A("target_branch", "required_effort"), IndexAt(A("family", "branch_profile"), L(0))),
            Eq(A("target_branch", "intervention_unit"), IndexAt(A("family", "branch_profile"), L(1))),
            *_branch_receipt_conditions("target_evidence_a", "target_action_a", "target_auth_a", "target_observation_a", "target_branch"),
            _authority_scope_branch_gate(
                "pol", "target_branch", "target_evidence_a", "target_action_a", "target_auth_a"),
            Not(Eq(A("target_branch", "precondition_state_key"),
                   A("target_branch", "expected_state_key"))),
            IfThenElse(Eq(A("family", "branch_index"), L(0)),
                       Eq(A("target_branch", "precondition_state_key"),
                          A("target", "recovery_branch_guard_state")), L(True)),
            IfThenElse(Eq(A("family", "branch_index"), target_branch_last_index),
                       And(Eq(A("target_branch", "expected_state_key"),
                              A("target", "recovery_branch_resume_state")),
                           Eq(A("target", "recovery_branch_resume_state"),
                              _step_field(target_next, 3))), L(True)),
            Not(existing)),
        [["add_node_if_absent", "binding", "ProcedureBranchProgramBinding", {
            "binding_id": T(StringConcat(L("procedure-branch-binding:"),
                                         A("family", "family_id"), L(":"),
                                         A("target", "procedure_id"))),
            "family_id": T(A("family", "family_id")),
            "target_procedure_id": T(A("target", "procedure_id")),
            "target_version_id": T(A("target", "version_id")),
            "target_branch_step_id": T(A("target_branch", "step_id")),
            "target_branch_receipt_id": T(A("target_branch", "source_receipt_id")),
            "target_branch_request_id": T(A("target_branch", "source_request_id")),
            "target_context_id": T(A("target_evidence_a", "task_context_id")),
            "status": "target_qualified", "execution_eligible": True,
            "executable": True, "provenance": "two_source_models_plus_one_target_branch_context"}],
         ["add_edge", "agent", "has_procedure_branch_program_binding", "binding", {}],
         ["add_edge", "binding", "qualifies_branch_family", "family", {}],
         ["add_edge", "binding", "has_target_procedure", "target", {}],
         ["add_edge", "binding", "qualifies_recovery_branch_step", "target_branch", {}]],
        batch=False)


def materialize_target_branch_step_from_receipt_rule():
    """Infer a target-local branch operation and boundary from its receipt."""
    existing = Exists(N("target", "has_recovery_branch_step"), "old_branch", L(True))
    alternative_action_matches = And(
        Not(Eq(A("alternative_action", "request_id"), A("action", "request_id"))),
        Not(Eq(A("alternative_action", "action_key"), A("action", "action_key"))),
        Eq(A("alternative_action", "status"), L("emitted")),
        Eq(A("alternative_action", "precondition_state_key"),
           A("action", "precondition_state_key")),
        Exists(N("alternative_action", "has_action_authorization"),
               "alternative_authorization",
               And(Eq(A("alternative_authorization", "status"), L("consumed")),
                   Eq(A("alternative_authorization", "request_id"),
                      A("alternative_action", "request_id")),
                   Eq(A("alternative_authorization", "action_key"),
                      A("alternative_action", "action_key")),
                   Eq(A("alternative_authorization", "sink_route"),
                      A("alternative_action", "sink_route")),
                   Eq(A("alternative_authorization", "source_epoch"),
                      A("alternative_action", "source_epoch")))),
        Exists(N("alternative_action", "has_procedure_action_observation"),
               "alternative_observation",
               And(Eq(A("alternative_observation", "status"), L("verified")),
                   Eq(A("alternative_observation", "action_request_id"),
                      A("alternative_action", "request_id")),
                   Eq(A("alternative_observation", "sink_receipt_id"),
                      A("alternative_action", "sink_receipt_id")),
                   Eq(A("alternative_observation", "source_epoch"),
                      A("alternative_action", "source_epoch")),
                   Eq(A("alternative_observation", "observed_state_key"),
                      A("observation", "observed_state_key")))))
    competing_mapping = Exists(
        N("target", "has_branch_evidence"), "alternative_evidence",
        And(Eq(A("alternative_evidence", "procedure_version_id"),
               A("target", "version_id")),
            Eq(A("alternative_evidence", "evidence_role"), L("recovery_branch")),
            Eq(A("alternative_evidence", "task_context_id"),
               A("evidence", "task_context_id")),
            Exists(N("alternative_evidence", "has_step_action_request"),
                   "alternative_action", alternative_action_matches)))
    return rule(
        "pl_materialize_target_branch_step_from_receipt_history", OFFLINE_AREA, 53,
        "Materialize a non-executable target branch step from a target-linked action, consumed authorization and verified observed effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"],
         ["target", "has_branch_evidence", "evidence"],
         ["evidence", "has_step_action_request", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"]],
        And(policy_on(),
            Eq(A("target", "status"), L("candidate")),
            Eq(A("target", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("target", "transfer_partition_role"), L("target_held_out")),
            Eq(A("evidence", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence", "procedure_version_id"), A("target", "version_id")),
            Eq(A("evidence", "revision_step_index"),
               A("target", "recovery_branch_step_index")),
            Eq(A("evidence", "status"), L("receipt_verified_step_success")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Eq(A("action", "precondition_state_key"),
               A("target", "recovery_branch_guard_state")),
            Eq(A("observation", "observed_state_key"),
               A("target", "recovery_branch_resume_state")),
            Eq(A("action", "expected_state_key"),
               A("observation", "observed_state_key")),
            Not(Eq(A("action", "request_id"), L(None))),
            Not(Eq(A("action", "sink_receipt_id"), L(None))),
            Not(Eq(A("action", "effect_duration"), L(None))),
            Not(Eq(A("action", "required_effort"), L(None))),
            Not(Eq(A("action", "intervention_unit"), L(None))),
            Not(competing_mapping),
            Not(existing)),
        [["add_node_if_absent", "branch", "ProcedureStep", {
            "step_id": T(StringConcat(A("target", "version_id"), L(":inferred-branch:"),
                                      A("action", "request_id"))),
            "step_index": T(A("target", "recovery_branch_step_index")),
            "branch_step_index": T(A("evidence", "branch_program_index")),
            "binding_status": "target_receipt_derived_candidate",
            "operation_key": T(A("action", "action_key")),
            "precondition_state_key": T(A("action", "precondition_state_key")),
            "expected_state_key": T(A("observation", "observed_state_key")),
            "effect_duration": T(A("action", "effect_duration")),
            "effect_values": T(A("action", "effect_values")),
            "required_effort": T(A("action", "required_effort")),
            "effect_times": T(A("action", "effect_times")),
            "effect_widths": T(A("action", "effect_widths")),
            "intervention_unit": T(A("action", "intervention_unit")),
            "source_request_id": T(A("action", "request_id")),
            "source_receipt_id": T(A("action", "sink_receipt_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "provenance": "target_native_receipt_role_inference"}],
         ["add_edge", "target", "has_recovery_branch_step", "branch", {}],
         ["add_edge", "branch", "has_revision_step_evidence", "evidence", {}]],
        batch=False)


def materialize_source_branch_step_from_receipts_rule(simplified=False):
    """Infer a source family's branch role from two independent native histories."""
    target_next = IndexAt(
        A("source", "program_term"),
        {"type": "Plus", "items": [A("source", "recovery_branch_step_index"), L(1)]})
    version_id = A("source", "version_id")
    existing = Exists(N("source", "has_recovery_branch_step"), "old_branch", L(True))
    match = [["agent", "has_process_lifting_policy", "pol"],
             ["agent", "has_procedure_definition", "source"],
             ["source", "has_branch_evidence", "evidence_a"],
             ["source", "has_branch_evidence", "evidence_b"],
             ["evidence_a", "has_step_action_request", "action_a"],
             ["evidence_b", "has_step_action_request", "action_b"],
             ["action_a", "has_action_authorization", "auth_a"],
             ["action_b", "has_action_authorization", "auth_b"],
             ["action_a", "has_procedure_action_observation", "observation_a"],
             ["action_b", "has_procedure_action_observation", "observation_b"]]
    if simplified:
        match.extend([
            ["source", "revises_procedure", "parent"],
            ["parent", "has_recovery_branch_step", "inherited_branch"],
        ])
    conditions = [
        policy_on(),
        Eq(A("source", "status"), L("candidate")),
        Eq(A("source", "revision_kind"),
           L("simplify_remove_step" if simplified else "expand_guarded_recovery_branch")),
        Eq(A("source", "transfer_partition_role"), L("source_witness")),
        Eq(A("source", "evidence_status"),
           L("revision_held_out_receipts_verified")),
        Eq(A("source", "feedback_chain_status"), L("verified")),
        Eq(A("evidence_a", "procedure_version_id"), version_id),
        Eq(A("evidence_b", "procedure_version_id"), version_id),
        Eq(A("evidence_a", "evidence_role"), L("recovery_branch")),
        Eq(A("evidence_b", "evidence_role"), L("recovery_branch")),
        Eq(A("evidence_a", "revision_step_index"),
           A("source", "recovery_branch_step_index")),
        Eq(A("evidence_b", "revision_step_index"),
           A("source", "recovery_branch_step_index")),
        Eq(A("evidence_a", "status"), L("receipt_verified_step_success")),
        Eq(A("evidence_b", "status"), L("receipt_verified_step_success")),
        Not(Eq(A("evidence_a", "task_context_id"), A("evidence_b", "task_context_id"))),
        Lt(A("evidence_a", "task_context_id"), A("evidence_b", "task_context_id")),
        Eq(A("action_a", "status"), L("emitted")),
        Eq(A("action_b", "status"), L("emitted")),
        Eq(A("action_a", "action_key"), A("action_b", "action_key")),
        Eq(A("action_a", "precondition_state_key"),
           A("source", "recovery_branch_guard_state")),
        Eq(A("action_b", "precondition_state_key"),
           A("source", "recovery_branch_guard_state")),
        Eq(A("action_a", "expected_state_key"),
           A("source", "recovery_branch_resume_state")),
        Eq(A("action_b", "expected_state_key"),
           A("source", "recovery_branch_resume_state")),
        Eq(A("source", "recovery_branch_resume_state"), _step_field(target_next, 3)),
        Eq(A("action_a", "effect_duration"), A("action_b", "effect_duration")),
        Eq(A("action_a", "effect_values"), A("action_b", "effect_values")),
        Eq(A("action_a", "required_effort"), A("action_b", "required_effort")),
        Eq(A("action_a", "effect_times"), A("action_b", "effect_times")),
        Eq(A("action_a", "effect_widths"), A("action_b", "effect_widths")),
        Eq(A("action_a", "intervention_unit"), A("action_b", "intervention_unit")),
        Eq(A("auth_a", "status"), L("consumed")),
        Eq(A("auth_b", "status"), L("consumed")),
        Eq(A("auth_a", "request_id"), A("action_a", "request_id")),
        Eq(A("auth_b", "request_id"), A("action_b", "request_id")),
        Eq(A("auth_a", "action_key"), A("action_a", "action_key")),
        Eq(A("auth_b", "action_key"), A("action_b", "action_key")),
        Eq(A("auth_a", "sink_route"), A("action_a", "sink_route")),
        Eq(A("auth_b", "sink_route"), A("action_b", "sink_route")),
        Eq(A("auth_a", "source_epoch"), A("action_a", "source_epoch")),
        Eq(A("auth_b", "source_epoch"), A("action_b", "source_epoch")),
        Eq(A("observation_a", "status"), L("verified")),
        Eq(A("observation_b", "status"), L("verified")),
        Eq(A("observation_a", "action_request_id"), A("action_a", "request_id")),
        Eq(A("observation_b", "action_request_id"), A("action_b", "request_id")),
        Eq(A("observation_a", "sink_receipt_id"), A("action_a", "sink_receipt_id")),
        Eq(A("observation_b", "sink_receipt_id"), A("action_b", "sink_receipt_id")),
        Eq(A("observation_a", "source_epoch"), A("action_a", "source_epoch")),
        Eq(A("observation_b", "source_epoch"), A("action_b", "source_epoch")),
        Eq(A("observation_a", "observed_state_key"),
           A("source", "recovery_branch_resume_state")),
        Eq(A("observation_b", "observed_state_key"),
           A("source", "recovery_branch_resume_state")),
        Not(Eq(A("action_a", "request_id"), A("action_b", "request_id"))),
        Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
        Not(Eq(A("action_a", "sink_receipt_id"), L(None))),
        Not(Eq(A("action_b", "sink_receipt_id"), L(None))),
        Not(existing),
    ]
    effects = [["add_node_if_absent", "branch", "ProcedureStep", {
        "step_id": T(StringConcat(version_id, L(":inferred-source-branch"))),
        "step_index": T({"type": "Plus", "items": [
            A("source", "recovery_branch_step_index"), L(1)]}),
        "branch_step_index": T(A("source", "recovery_branch_step_index")),
        "binding_status": "source_local_verified",
        "operation_key": T(A("action_a", "action_key")),
        "precondition_state_key": T(A("action_a", "precondition_state_key")),
        "expected_state_key": T(A("observation_a", "observed_state_key")),
        "effect_duration": T(A("action_a", "effect_duration")),
        "effect_values": T(A("action_a", "effect_values")),
        "required_effort": T(A("action_a", "required_effort")),
        "effect_times": T(A("action_a", "effect_times")),
        "effect_widths": T(A("action_a", "effect_widths")),
        "intervention_unit": T(A("action_a", "intervention_unit")),
        "source_request_id": T(A("action_a", "request_id")),
        "source_receipt_id": T(A("action_a", "sink_receipt_id")),
        "source_epoch": T(A("action_a", "source_epoch")),
        "provenance": ("simplified_parent_branch_two_context_native_receipts"
                       if simplified else
                       "guarded_expansion_branch_two_context_native_receipts"),
    }],
               ["add_edge", "source", "has_recovery_branch_step", "branch", {}],
               ["add_edge", "branch", "has_revision_step_evidence", "evidence_a", {}],
               ["add_edge", "branch", "has_revision_step_evidence", "evidence_b", {}]]
    if simplified:
        conditions.extend([
            Eq(A("inherited_branch", "branch_step_index"),
               A("source", "recovery_branch_step_index")),
        ])
        effects.append(["add_edge", "branch", "inherited_from_parent_step",
                        "inherited_branch", {}])
    return rule(
        "pl_materialize_source_branch_from_two_receipts" +
        ("_simplified" if simplified else "_expanded"),
        OFFLINE_AREA, 53,
        "Infer a source procedure's guarded branch role only from two distinct contexts with matching native action, authorization, receipt and observed effect.",
        match, And(*conditions), effects, batch=False)


def qualify_local_branch_from_independent_histories_rule():
    """Qualify a target-local guarded branch after two native local witnesses."""
    target_next = IndexAt(
        A("target", "program_term"),
        {"type": "Plus", "items": [A("target", "recovery_branch_step_index"), L(1)]})
    binding_id = StringConcat(
        L("local-procedure-branch-binding:"), A("target", "version_id"))
    existing = Exists(
        N("agent", "has_procedure_branch_program_binding"), "old_binding",
        Eq(A("old_binding", "binding_id"), binding_id))
    later_pair_exists = Exists(
        N("branch", "has_revision_step_evidence"), "intervening_evidence",
        And(Lt(A("evidence_a", "task_context_id"),
               A("intervening_evidence", "task_context_id")),
            Lt(A("intervening_evidence", "task_context_id"),
               A("evidence_b", "task_context_id"))))
    return rule(
        "pl_qualify_local_guarded_branch_from_two_receipt_histories",
        OFFLINE_AREA, 56,
        "Qualify a procedure's own guarded recovery branch from two distinct target-local native receipt histories without requiring a source family.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"],
         ["target", "has_recovery_branch_step", "branch"],
         ["branch", "has_revision_step_evidence", "evidence_a"],
         ["branch", "has_revision_step_evidence", "evidence_b"],
         ["evidence_a", "has_step_action_request", "action_a"],
         ["evidence_b", "has_step_action_request", "action_b"],
         ["action_a", "has_action_authorization", "auth_a"],
         ["action_b", "has_action_authorization", "auth_b"],
         ["action_a", "has_procedure_action_observation", "observation_a"],
         ["action_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(),
            Eq(A("pol", "independent_branch_qualification_enabled"), L(1.0)),
            Eq(A("target", "status"), L("candidate")),
            Or(Eq(A("target", "revision_kind"), L("expand_guarded_recovery_branch")),
               _branch_version_kind_ok("target", "branch")),
            Eq(A("target", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            Or(Eq(A("branch", "binding_status"), L("source_local_verified")),
               Eq(A("branch", "binding_status"),
                  L("target_receipt_derived_candidate"))),
            Eq(A("target", "recovery_branch_step_index"),
               A("evidence_a", "revision_step_index")),
            Eq(Count(N("target", "has_recovery_branch_step")), L(1)),
            Gte(Count(N("branch", "has_revision_step_evidence")), L(2)),
            Eq(A("evidence_a", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_b", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_a", "procedure_version_id"), A("target", "version_id")),
            Eq(A("evidence_b", "procedure_version_id"), A("target", "version_id")),
            Eq(A("evidence_a", "revision_step_index"),
               A("target", "recovery_branch_step_index")),
            Eq(A("evidence_b", "revision_step_index"),
               A("target", "recovery_branch_step_index")),
            Eq(A("evidence_a", "branch_program_index"), A("branch", "branch_step_index")),
            Eq(A("evidence_b", "branch_program_index"), A("branch", "branch_step_index")),
            Not(Eq(A("evidence_a", "task_context_id"), A("evidence_b", "task_context_id"))),
            Lt(A("evidence_a", "task_context_id"), A("evidence_b", "task_context_id")),
            Not(later_pair_exists),
            Not(Eq(A("action_a", "request_id"), A("action_b", "request_id"))),
            Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
            _branch_source_receipt_anchor("branch", "action_a", "action_b"),
            *_branch_receipt_conditions(
                "evidence_a", "action_a", "auth_a", "observation_a", "branch"),
            *_branch_receipt_conditions(
                "evidence_b", "action_b", "auth_b", "observation_b", "branch"),
            _authority_scope_branch_gate(
                "pol", "branch", "evidence_a", "action_a", "auth_a"),
            _authority_scope_branch_gate(
                "pol", "branch", "evidence_b", "action_b", "auth_b"),
            Eq(A("branch", "precondition_state_key"),
               A("target", "recovery_branch_guard_state")),
            Not(Eq(A("branch", "precondition_state_key"),
                   A("branch", "expected_state_key"))),
            Eq(A("branch", "expected_state_key"),
               A("target", "recovery_branch_resume_state")),
            Eq(A("target", "recovery_branch_resume_state"),
               _step_field(target_next, 3)),
            Not(existing)),
        [["add_node_if_absent", "binding", "ProcedureBranchProgramBinding", {
            "binding_id": T(binding_id), "family_id": L(None),
            "target_procedure_id": T(A("target", "procedure_id")),
            "target_version_id": T(A("target", "version_id")),
            "target_branch_step_id": T(A("branch", "step_id")),
            "target_branch_receipt_id": T(A("branch", "source_receipt_id")),
            "target_branch_request_id": T(A("branch", "source_request_id")),
            "target_context_pair": T(Vec(A("evidence_a", "task_context_id"),
                                          A("evidence_b", "task_context_id"))),
            "target_local_history_count": 2, "source_history_count": 0,
            "status": "target_qualified", "binding_status": "independently_qualified_local_branch",
            "execution_eligible": True, "executable": True,
            "provenance": "two_target_local_native_branch_receipts"}],
         ["add_edge", "agent", "has_procedure_branch_program_binding", "binding", {}],
         ["add_edge", "binding", "has_target_procedure", "target", {}],
         ["add_edge", "binding", "qualifies_recovery_branch_step", "branch", {}]],
        batch=False)


def _family_match_starts(family_template, family_step_count, role_program,
                        family=None):
    """Find unique contiguous, receipt-linked occurrences of a family template."""
    positions = IndexedMap(role_program, "family_search_step", "family_search_start",
                           V("family_search_start"))
    candidate_start = V("family_candidate_start")
    candidate_window = _normalized_role_window(
        role_program, candidate_start, family_step_count)
    profile_ok = (IfThenElse(
        Eq(A(family, "profile_mode"), L("generalized")),
        _family_segment_profile_bounds_match(family, candidate_window), L(True))
        if family is not None else L(True))
    return FilterList(
        positions, "family_candidate_start",
        And(Covers(family_template, candidate_window), profile_ok))


def procedure_target_alignment_rule():
    """Propose a third-domain alignment only from its own verified history."""
    matches = _family_match_starts(A("family", "program_template"),
                                   A("family", "step_count"),
                                   A("target", "role_program_term"), "family")
    match_start = IndexAt(matches, L(0))
    matched_roles = _normalized_role_window(
        A("target", "role_program_term"), match_start, A("family", "step_count"))
    profile_bounds_match = IfThenElse(
        Eq(A("family", "profile_mode"), L("generalized")),
        _family_segment_profile_bounds_match("family", matched_roles), L(True))
    alignment = PAntiUnifyWitness(
        Vec(A("family", "program_template"), matched_roles))
    binding_id = StringConcat(L("procedure-binding:"), A("family", "family_id"), L(":"),
                              A("target", "procedure_id"))
    existing = Exists(N("agent", "has_procedure_program_binding"), "old",
                      Eq(A("old", "binding_id"), binding_id))
    return rule(
        "pl_align_verified_target_procedure_to_family", OFFLINE_AREA, 39,
        "Align a third-domain receipt-verified procedure only when exactly one normalized contiguous role window matches a witnessed family; keep the target binding non-executable.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_program_family", "family"],
         ["agent", "has_procedure_definition", "target"]],
        And(policy_on(),
            _measured_profile_coverage("pol", "target"),
            _authority_scope_window_coverage(
                "pol", "target", match_start, A("family", "step_count")),
            Or(Eq(A("pol", "require_measured_action_profiles_for_transfer"), L(0.0)),
               Eq(A("target", "role_program_provenance"),
                  L("sink_measured_action_profiles"))),
            Eq(A("family", "status"), L("witnessed_candidate")),
            Eq(A("family", "executable"), L(False)),
            Eq(A("target", "status"), L("candidate")),
            Or(Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
               Eq(A("target", "evidence_status"),
                  L("revision_held_out_receipts_verified"))),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            Not(Eq(A("target", "source_model_id"),
                   IndexAt(A("family", "source_models"), L(0)))),
            Not(Eq(A("target", "source_model_id"),
                   IndexAt(A("family", "source_models"), L(1)))),
            Eq(Count(matches), L(1)),
            profile_bounds_match,
            Not(existing)),
        [["add_node_if_absent", "binding", "ProcedureProgramBinding", {
            "binding_id": T(StringConcat(L("procedure-binding:"),
                                         A("family", "family_id"), L(":"),
                                         A("target", "procedure_id"))),
            "status": "target_alignment_candidate",
            "family_id": T(A("family", "family_id")),
            "source_pair": T(A("family", "source_pair")),
            "target_procedure_id": T(A("target", "procedure_id")),
            "target_model_id": T(A("target", "source_model_id")),
            "target_task_id": T(A("target", "source_task_id")),
            "target_program_term": T(A("target", "program_term")),
            "target_role_program_term": T(A("target", "role_program_term")),
            "matched_target_role_program_term": T(matched_roles),
            "matched_target_start_index": T(match_start),
            "matched_target_step_count": T(A("family", "step_count")),
            "target_alignment_witness": T(alignment),
            "binding_status": "target_history_verified",
            "executable": False,
            "target_independent_qualification_required": True,
            "provenance": "third_domain_receipt_backed_unique_window_alignment"}],
         ["add_edge", "agent", "has_procedure_program_binding", "binding", {}],
         ["add_edge", "binding", "binds_procedure_family", "family", {}],
         ["add_edge", "binding", "has_target_procedure", "target", {}]],
        batch=False)


def procedure_target_qualification_rule():
    """Qualify a target operation mapping from two independent local histories."""
    matches = _family_match_starts(A("family", "program_template"),
                                   A("family", "step_count"),
                                   A("second", "role_program_term"), "family")
    duplicate = Exists(N("binding", "has_binding_qualification"), "old", L(True))
    related_revision = Or(
        Exists(N("first", "revises_procedure"), "first_parent",
               Eq(V("first_parent"), V("second"))),
        Exists(N("second", "revises_procedure"), "second_parent",
               Eq(V("second_parent"), V("first"))))
    return rule(
        "pl_qualify_target_binding_from_repeated_local_receipts", OFFLINE_AREA, 40,
        "Qualify a target mapping only after two distinct target tasks each provide a whole-path receipt-verified program with exactly one matching normalized family window.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "binds_procedure_family", "family"],
         ["binding", "has_target_procedure", "first"],
         ["agent", "has_procedure_definition", "second"]],
        And(policy_on(),
            Eq(A("binding", "status"), L("target_alignment_candidate")),
            Eq(A("binding", "executable"), L(False)),
            Or(Eq(A("first", "evidence_status"), L("whole_path_receipt_verified")),
               Eq(A("first", "evidence_status"),
                  L("revision_held_out_receipts_verified"))),
            Eq(A("second", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("first", "feedback_chain_status"), L("verified")),
            Eq(A("second", "feedback_chain_status"), L("verified")),
            Eq(A("first", "status"), L("candidate")),
            Eq(A("second", "status"), L("candidate")),
            Not(Eq(V("first"), V("second"))),
            Eq(A("first", "source_model_id"), A("binding", "target_model_id")),
            Eq(A("second", "source_model_id"), A("binding", "target_model_id")),
            Not(Eq(A("first", "source_task_id"), A("second", "source_task_id"))),
            Not(related_revision),
            Eq(Count(matches), L(1)),
            Not(duplicate)),
        [["add_node_if_absent", "qualification", "ProcedureBindingQualification", {
            "qualification_id": T(StringConcat(L("procedure-qualification:"),
                                                A("binding", "binding_id"))),
            "status": "qualified_from_independent_target_histories",
            "binding_id": T(A("binding", "binding_id")),
            "family_id": T(A("family", "family_id")),
            "target_model_id": T(A("binding", "target_model_id")),
            "target_task_pair": T(Vec(A("first", "source_task_id"),
                                       A("second", "source_task_id"))),
            "target_procedure_pair": T(Vec(A("first", "procedure_id"),
                                           A("second", "procedure_id"))),
            "target_match_start_pair": T(Vec(A("binding", "matched_target_start_index"),
                                               IndexAt(matches, L(0)))),
            "receipt_verified_history_count": 2,
            "provenance": "two_distinct_target_tasks"}],
         ["add_edge", "agent", "has_procedure_binding_qualification", "qualification", {}],
         ["add_edge", "binding", "has_binding_qualification", "qualification", {}],
         ["add_edge", "qualification", "qualifies_binding", "binding", {}],
         ["set_attr", "binding", "status", "target_qualified"],
         ["set_attr", "binding", "binding_status", "independently_qualified"],
         ["set_attr", "binding", "target_independent_qualification_required", False],
         ["set_attr", "binding", "execution_eligible", True],
         ["set_attr", "binding", "executable", True]],
        batch=False)


def _verified_procedure_history(procedure, label):
    """Require every stored procedure step to resolve to its native receipt."""
    steps = N(procedure, "has_procedure_step")
    step = f"{label}_step"
    action = f"{label}_action"
    authorization = f"{label}_authorization"
    imagined_observation = f"{label}_imagined_observation"
    procedure_observation = f"{label}_procedure_observation"
    valid_action = And(
        Eq(A(action, "status"), L("emitted")),
        Eq(A(action, "request_id"), A(step, "source_request_id")),
        Eq(A(action, "sink_receipt_id"), A(step, "source_receipt_id")),
        Eq(A(action, "source_epoch"), A(step, "source_epoch")),
        Eq(A(action, "action_key"), A(step, "operation_key")),
        Eq(A(action, "expected_state_key"), A(step, "expected_state_key")),
        Eq(Count(N(action, "has_action_authorization")), L(1)),
        Eq({"type": "Plus", "items": [
            Count(N(action, "has_action_observation")),
            Count(N(action, "has_procedure_action_observation")),
        ]}, L(1)),
        Exists(N(action, "has_action_authorization"), authorization,
               And(Eq(A(authorization, "status"), L("consumed")),
                   Eq(A(authorization, "request_id"), A(action, "request_id")),
                   Eq(A(authorization, "action_key"), A(action, "action_key")),
                   Eq(A(authorization, "sink_route"), A(action, "sink_route")),
                   Eq(A(authorization, "source_epoch"), A(action, "source_epoch")))),
        Or(
            And(Eq(Count(N(action, "has_action_observation")), L(1)),
                Exists(N(action, "has_action_observation"), imagined_observation,
                       And(Eq(A(imagined_observation, "status"), L("verified")),
                           Eq(A(imagined_observation, "action_request_id"),
                              A(action, "request_id")),
                           Eq(A(imagined_observation, "sink_receipt_id"),
                              A(action, "sink_receipt_id")),
                           Eq(A(imagined_observation, "source_epoch"),
                              A(action, "source_epoch")),
                           Eq(A(imagined_observation, "observed_state_key"),
                              A(step, "expected_state_key"))))),
            And(Eq(Count(N(action, "has_procedure_action_observation")), L(1)),
                Exists(N(action, "has_procedure_action_observation"),
                       procedure_observation,
                       And(Eq(A(procedure_observation, "status"), L("verified")),
                           Eq(A(procedure_observation, "action_request_id"),
                              A(action, "request_id")),
                           Eq(A(procedure_observation, "sink_receipt_id"),
                              A(action, "sink_receipt_id")),
                           Eq(A(procedure_observation, "source_epoch"),
                              A(action, "source_epoch")),
                           Eq(A(procedure_observation, "observed_state_key"),
                              A(step, "expected_state_key"))))))
    )
    invalid_steps = FilterList(
        steps, step,
        Not(And(Eq(A(step, "binding_status"), L("source_local_verified")),
                Gte(A(step, "step_index"), L(1)),
                Lte(A(step, "step_index"), A(procedure, "step_count")),
                Not(Eq(A(step, "source_request_id"), L(None))),
                Not(Eq(A(step, "source_receipt_id"), L(None))),
                Eq(Count(N(step, "derived_from_action_request")), L(1)),
                Exists(N(step, "derived_from_action_request"), action,
                       valid_action))))
    return And(Eq(Count(steps), A(procedure, "step_count")),
               Eq(Count(invalid_steps), L(0)))


def materialize_step_authority_scope_from_receipt_rule():
    """Carry the G3-resolved scope onto a step only from its consumed receipt."""
    return rule(
        "pl_materialize_step_authority_scope_from_g3_receipt",
        OFFLINE_AREA, 38,
        "Attach a graph-resolved authority scope to an acquired step only when its source action and consumed authorization match the stored receipt lineage.",
        [["agent", "has_procedure_definition", "procedure"],
         ["procedure", "has_procedure_step", "step"],
         ["step", "derived_from_action_request", "action"],
         ["action", "has_authority_scope", "scope"],
         ["action", "has_action_authorization", "authorization"]],
        And(Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "authority_scope_required"), L(True)),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("step", "source_request_id"), A("action", "request_id")),
            Eq(A("step", "source_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("step", "source_epoch"), A("action", "source_epoch")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("action", "authority_scope_token"), A("scope", "scope_token")),
            Eq(A("authorization", "authority_scope_token"),
               A("scope", "scope_token")),
            Eq(Count(N("action", "has_action_authorization")), L(1)),
            Eq(Count(N("action", "has_authority_scope")), L(1)),
            Eq(Count(N("step", "has_authority_scope")), L(0)),
            Not(Eq(A("scope", "scope_token"), L(None))),
            Not(Eq(A("scope", "scope_token"), L("")))),
        [["add_edge", "step", "has_authority_scope", "scope", {}],
         ["set_attr", "step", "authority_scope_token", T(A("scope", "scope_token"))]],
        batch=False)


def materialize_branch_authority_scope_from_receipt_rule():
    """Carry scoped G3 authority onto a revision branch from its receipt evidence."""
    return rule(
        "pl_materialize_branch_authority_scope_from_g3_receipt",
        OFFLINE_AREA, 39,
        "Attach the branch's graph-resolved authority scope only from a scoped emitted action, consumed authorization and matching branch-context receipt evidence.",
        [["agent", "has_procedure_definition", "procedure"],
         ["procedure", "has_recovery_branch_step", "branch"],
         ["branch", "has_revision_step_evidence", "evidence"],
         ["evidence", "has_step_action_request", "action"],
         ["action", "has_authority_scope", "scope"],
         ["action", "has_action_authorization", "authorization"]],
        And(Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "authority_scope_required"), L(True)),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("evidence", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence", "task_context_id"), A("action", "task_context_id")),
            Eq(A("action", "sink_receipt_id"), A("branch", "source_receipt_id")),
            Eq(A("action", "request_id"), A("branch", "source_request_id")),
            Eq(A("action", "source_epoch"), A("branch", "source_epoch")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("action", "authority_scope_token"), A("scope", "scope_token")),
            Eq(A("authorization", "authority_scope_token"), A("scope", "scope_token")),
            Eq(Count(N("action", "has_action_authorization")), L(1)),
            Eq(Count(N("action", "has_authority_scope")), L(1)),
            Eq(Count(N("branch", "has_authority_scope")), L(0)),
            Not(Eq(A("scope", "scope_token"), L(None))),
            Not(Eq(A("scope", "scope_token"), L("")))),
        [["add_edge", "branch", "has_authority_scope", "scope", {}],
         ["set_attr", "branch", "authority_scope_token", T(A("scope", "scope_token"))]],
        batch=False)


def bind_scope_to_selected_main_action_rule():
    return rule(
        "pl_bind_scope_to_selected_main_procedure_action",
        ONLINE_AREA, 40.5,
        "Carry the qualified target step's authority scope onto its newly selected action request before authorization or sink release.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_action_request", "action"],
         ["action", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["target", "has_procedure_step", "step"],
         ["step", "has_authority_scope", "scope"]],
        And(policy_on(),
            Eq(A("pol", "require_authority_scope_for_transfer"), L(1.0)),
            Eq(A("action", "status"), L("selected")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("step", "step_index"),
               {"type": "Plus", "items": [A("action", "procedure_step_index"), L(1)]}),
            Eq(A("action", "authority_scope_required"), L(True)),
            Eq(A("action", "authority_scope_token"), A("scope", "scope_token")),
            Eq(Count(N("action", "has_authority_scope")), L(0))),
        [["add_edge", "action", "has_authority_scope", "scope", {}]],
        batch=False)


def bind_scope_to_selected_branch_action_rule():
    return rule(
        "pl_bind_scope_to_selected_recovery_action",
        ONLINE_AREA, 40.6,
        "Carry a qualified recovery branch step's authority scope onto its selected action request before authorization or sink release.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_action_request", "action"],
         ["action", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["target", "has_recovery_branch_step", "branch_step"],
         ["branch_step", "has_authority_scope", "scope"]],
        And(policy_on(),
            Eq(A("pol", "require_authority_scope_for_transfer"), L(1.0)),
            Eq(A("action", "status"), L("selected")),
            Eq(A("action", "procedure_branch"), L(True)),
            Eq(A("action", "recovery_branch_cursor"),
               A("branch_step", "branch_step_index")),
            Eq(A("action", "authority_scope_required"), L(True)),
            Eq(A("action", "authority_scope_token"), A("scope", "scope_token")),
            Eq(Count(N("action", "has_authority_scope")), L(0))),
        [["add_edge", "action", "has_authority_scope", "scope", {}]],
        batch=False)


def bind_scope_to_selected_main_action_rule():
    return rule(
        "pl_bind_scope_to_selected_main_procedure_action",
        ONLINE_AREA, 40.5,
        "Carry the qualified target step's authority scope onto its newly selected action request before authorization or sink release.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_action_request", "action"],
         ["action", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["target", "has_procedure_step", "step"],
         ["step", "has_authority_scope", "scope"]],
        And(policy_on(),
            Eq(A("pol", "require_authority_scope_for_transfer"), L(1.0)),
            Eq(A("action", "status"), L("selected")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("step", "step_index"),
               {"type": "Plus", "items": [A("action", "procedure_step_index"), L(1)]}),
            Eq(A("action", "authority_scope_required"), L(True)),
            Eq(A("action", "authority_scope_token"), A("scope", "scope_token")),
            Eq(Count(N("action", "has_authority_scope")), L(0))),
        [["add_edge", "action", "has_authority_scope", "scope", {}]],
        batch=False)


def bind_scope_to_selected_branch_action_rule():
    return rule(
        "pl_bind_scope_to_selected_recovery_action",
        ONLINE_AREA, 40.6,
        "Carry a qualified recovery branch step's authority scope onto its selected action request before authorization or sink release.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_action_request", "action"],
         ["action", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["target", "has_recovery_branch_step", "branch_step"],
         ["branch_step", "has_authority_scope", "scope"]],
        And(policy_on(),
            Eq(A("pol", "require_authority_scope_for_transfer"), L(1.0)),
            Eq(A("action", "status"), L("selected")),
            Eq(A("action", "procedure_branch"), L(True)),
            Eq(A("action", "recovery_branch_cursor"),
               A("branch_step", "branch_step_index")),
            Eq(A("action", "authority_scope_required"), L(True)),
            Eq(A("action", "authority_scope_token"), A("scope", "scope_token")),
            Eq(Count(N("action", "has_authority_scope")), L(0))),
        [["add_edge", "action", "has_authority_scope", "scope", {}]],
        batch=False)


def materialize_measured_procedure_step_profile_rule():
    """Replace only projected profile fields backed by a receipt-linked sink reading."""
    return rule(
        "pl_materialize_measured_step_profiles_from_sink_observations",
        OFFLINE_AREA, 30,
        "When measured-profile transfer is enabled, replace projected duration, effort and unit only from a verified profile observation linked to the same action receipt and observed effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "procedure"],
         ["procedure", "has_procedure_step", "step"],
         ["step", "derived_from_action_request", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_action_profile_observation", "profile_obs"]],
        And(policy_on(),
            Eq(A("pol", "require_measured_action_profiles_for_transfer"), L(1.0)),
            Eq(A("procedure", "status"), L("candidate")),
            Eq(A("procedure", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("procedure", "feedback_chain_status"), L("verified")),
            Eq(A("step", "binding_status"), L("source_local_verified")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("profile_obs", "status"), L("verified")),
            Eq(A("profile_obs", "evidence_origin"), L("native_sink_measurement")),
            Eq(A("profile_obs", "action_request_id"), A("action", "request_id")),
            Eq(A("profile_obs", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("profile_obs", "source_epoch"), A("action", "source_epoch")),
            Eq(A("profile_obs", "observed_state_key"), A("step", "expected_state_key")),
            Gte(A("profile_obs", "observed_duration"), L(0.0)),
            Gte(Count(A("profile_obs", "observed_effort")), L(1)),
            Not(Eq(A("profile_obs", "observed_intervention_unit"), L(None))),
            Not(Eq(A("step", "profile_evidence_status"), L("sink_measured"))),
            _verified_procedure_history("procedure", "measured_profile")),
        [["set_attr", "step", "projected_effect_duration", T(A("step", "effect_duration"))],
         ["set_attr", "step", "projected_required_effort", T(A("step", "required_effort"))],
         ["set_attr", "step", "projected_intervention_unit", T(A("step", "intervention_unit"))],
         ["set_attr", "step", "effect_duration", T(A("profile_obs", "observed_duration"))],
         ["set_attr", "step", "required_effort", T(A("profile_obs", "observed_effort"))],
         ["set_attr", "step", "intervention_unit",
          T(A("profile_obs", "observed_intervention_unit"))],
         ["set_attr", "step", "profile_evidence_status", "sink_measured"],
         ["add_edge", "step", "has_action_profile_observation", "profile_obs", {}]],
        batch=False)


def materialize_measured_profile_role_program_rule():
    steps = N("target", "has_procedure_step")
    measured_steps = FilterList(
        steps, "measured_role_step",
        Eq(A("measured_role_step", "profile_evidence_status"), L("sink_measured")))
    return rule(
        "pl_materialize_role_program_from_measured_action_profiles",
        OFFLINE_AREA, 31,
        "Rebuild normalized alignment roles from measured target profiles only after every target step has a receipt-linked sink measurement.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"]],
        And(policy_on(),
            Eq(A("pol", "require_measured_action_profiles_for_transfer"), L(1.0)),
            Eq(A("target", "status"), L("candidate")),
            Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            Gt(A("target", "step_count"), L(0)),
            Eq(Count(steps), A("target", "step_count")),
            Eq(Count(measured_steps), A("target", "step_count")),
            _verified_procedure_history("target", "measured_roles"),
            Not(Eq(A("target", "role_program_provenance"),
                   L("sink_measured_action_profiles")))),
        [["set_attr", "target", "path_role_program_term",
          T(A("target", "role_program_term"))],
         ["set_attr", "target", "role_program_term",
          T(_induced_role_program_term("target"))],
         ["set_attr", "target", "role_program_provenance",
          "sink_measured_action_profiles"]],
        batch=False)


def qualify_local_procedure_from_independent_histories_rule():
    """Make a locally learned procedure executable without a transfer family."""
    def locally_verified_history(procedure):
        return And(
            Eq(A(procedure, "status"), L("candidate")),
            Or(Eq(A(procedure, "evidence_status"), L("whole_path_receipt_verified")),
               And(Eq(A(procedure, "revision_kind"), L("simplify_remove_step")),
                   Eq(A(procedure, "evidence_status"),
                      L("revision_held_out_receipts_verified")),
                   Eq(A(procedure, "transfer_partition_role"), L("target_held_out"))),
               And(Eq(A(procedure, "revision_kind"),
                      L("expand_guarded_recovery_branch")),
                   Eq(A(procedure, "evidence_status"),
                      L("revision_held_out_receipts_verified")),
                   Eq(A(procedure, "transfer_partition_role"), L("target_held_out")))))

    roles_a = _normalized_role_window(A("a", "role_program_term"), L(0),
                                      A("a", "step_count"))
    roles_b = _normalized_role_window(A("b", "role_program_term"), L(0),
                                      A("b", "step_count"))
    witness = PAntiUnifyWitness(Vec(roles_a, roles_b))
    template = IndexAt(witness, L(0))
    matches = _family_match_starts(template, A("a", "step_count"),
                                   A("b", "role_program_term"))
    units_a = MapList(A("a", "role_program_term"), "local_unit_step_a",
                      IndexAt(IndexAt(V("local_unit_step_a"), L(5)), L(3)))
    units_b = MapList(A("b", "role_program_term"), "local_unit_step_b",
                      IndexAt(IndexAt(V("local_unit_step_b"), L(5)), L(3)))
    binding_id = StringConcat(L("local-procedure-binding:"), A("a", "procedure_id"),
                              L(":"), A("b", "procedure_id"))
    existing = Exists(N("agent", "has_procedure_program_binding"), "old_binding",
                      Eq(A("old_binding", "binding_id"), binding_id))
    related_revision = Or(
        Exists(N("a", "revises_procedure"), "a_parent",
               Eq(V("a_parent"), V("b"))),
        Exists(N("b", "revises_procedure"), "b_parent",
               Eq(V("b_parent"), V("a"))))
    return rule(
        "pl_qualify_local_procedure_from_two_verified_histories", OFFLINE_AREA, 40,
        "Qualify a locally learned procedure without a transfer family when two distinct task histories from one model have a unique causal-role alignment and every step resolves to a consumed authorization and verified receipt.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "a"],
         ["agent", "has_procedure_definition", "b"]],
        And(policy_on(), Lt(V("a"), V("b")),
            locally_verified_history("a"),
            locally_verified_history("b"),
            Eq(A("a", "feedback_chain_status"), L("verified")),
            Eq(A("b", "feedback_chain_status"), L("verified")),
            Eq(A("a", "source_model_id"), A("b", "source_model_id")),
            Not(Eq(A("a", "source_task_id"), A("b", "source_task_id"))),
            Not(related_revision),
            Gt(A("a", "step_count"), L(0)),
            Eq(A("a", "step_count"), A("b", "step_count")),
            Eq(units_a, units_b),
            Not(Eq(A("a", "role_program_term"), L(None))),
            Not(Eq(A("b", "role_program_term"), L(None))),
            Eq(Count(matches), L(1)),
            _verified_procedure_history("a", "local_a"),
            _verified_procedure_history("b", "local_b"),
            Not(existing)),
        [["add_node_if_absent", "binding", "ProcedureProgramBinding", {
            "binding_id": T(binding_id), "status": "target_qualified",
            "binding_status": "independently_qualified_local_procedure",
            "target_procedure_id": T(A("a", "procedure_id")),
            "target_model_id": T(A("a", "source_model_id")),
            "target_task_id": T(A("a", "source_task_id")),
            "target_program_term": T(A("a", "program_term")),
            "target_role_program_term": T(A("a", "role_program_term")),
            "matched_target_role_program_term": T(roles_a),
            "matched_target_start_index": 0,
            "matched_target_step_count": T(A("a", "step_count")),
            "execution_eligible": True, "executable": True,
            "target_independent_qualification_required": False,
            "provenance": "two_distinct_local_tasks_receipt_verified"}],
         ["add_node_if_absent", "qualification", "ProcedureBindingQualification", {
            "qualification_id": T(StringConcat(L("local-procedure-qualification:"),
                                                A("a", "procedure_id"), L(":"),
                                                A("b", "procedure_id"))),
            "status": "qualified_from_independent_target_histories",
            "binding_id": T(binding_id),
            "target_model_id": T(A("a", "source_model_id")),
            "target_task_pair": T(Vec(A("a", "source_task_id"),
                                       A("b", "source_task_id"))),
            "target_procedure_pair": T(Vec(A("a", "procedure_id"),
                                           A("b", "procedure_id"))),
            "target_match_start_pair": T(Vec(L(0), IndexAt(matches, L(0)))),
            "target_local_history_count": 2, "source_history_count": 0,
            "receipt_verified_history_count": 2,
            "provenance": "two_distinct_local_tasks_receipt_verified"}],
         ["add_edge", "agent", "has_procedure_program_binding", "binding", {}],
         ["add_edge", "binding", "has_target_procedure", "a", {}],
         ["add_edge", "agent", "has_procedure_binding_qualification", "qualification", {}],
         ["add_edge", "binding", "has_binding_qualification", "qualification", {}],
         ["add_edge", "qualification", "qualifies_binding", "binding", {}]],
        batch=False)


def procedure_target_qualification_from_family_rule():
    """Let a witnessed cross-domain family reduce target-local examples to one."""
    matches = _family_match_starts(A("family", "program_template"),
                                   A("family", "step_count"),
                                   A("target", "role_program_term"), "family")
    duplicate = Exists(N("binding", "has_binding_qualification"), "old", L(True))
    source_model_a = IndexAt(A("family", "source_models"), L(0))
    source_model_b = IndexAt(A("family", "source_models"), L(1))
    source_task_a = IndexAt(A("family", "source_tasks"), L(0))
    source_task_b = IndexAt(A("family", "source_tasks"), L(1))
    source_evidence_a = IndexAt(A("family", "source_evidence_statuses"), L(0))
    source_evidence_b = IndexAt(A("family", "source_evidence_statuses"), L(1))
    source_feedback_a = IndexAt(A("family", "source_feedback_chain_statuses"), L(0))
    source_feedback_b = IndexAt(A("family", "source_feedback_chain_statuses"), L(1))
    source_receipts_a = IndexAt(A("family", "source_receipt_ids"), L(0))
    source_receipts_b = IndexAt(A("family", "source_receipt_ids"), L(1))
    source_requests_a = IndexAt(A("family", "source_request_ids"), L(0))
    source_requests_b = IndexAt(A("family", "source_request_ids"), L(1))
    source_trace_steps_a = IndexAt(A("family", "source_trace_step_counts"), L(0))
    source_trace_steps_b = IndexAt(A("family", "source_trace_step_counts"), L(1))
    source_outcome_invariant_a = IndexAt(
        A("family", "source_goal_outcome_invariant_ids"), L(0))
    source_outcome_invariant_b = IndexAt(
        A("family", "source_goal_outcome_invariant_ids"), L(1))
    local_target_invariant = Exists(
        N("target", "implements_capability_invariant"), "target_invariant",
        Eq(V("family_invariant"), V("target_invariant")))
    inherited_target_invariant = Exists(
        N("target", "revises_procedure"), "invariant_parent",
        Exists(
            N("invariant_parent", "implements_capability_invariant"),
            "parent_invariant",
            Eq(V("family_invariant"), V("parent_invariant"))))
    local_target_outcome = Exists(
        N("target", "derived_from_capability_outcome"), "target_outcome",
        Exists(
            N("target_outcome", "preserves_capability_invariant"),
            "target_outcome_invariant",
            Eq(V("family_invariant"), V("target_outcome_invariant"))))
    inherited_target_outcome = Exists(
        N("target", "revises_procedure"), "outcome_parent",
        Exists(
            N("outcome_parent", "derived_from_capability_outcome"),
            "parent_outcome",
            Exists(
                N("parent_outcome", "preserves_capability_invariant"),
                "parent_outcome_invariant",
                Eq(V("family_invariant"), V("parent_outcome_invariant")))))
    grounded_target = Exists(
        N("family", "witnesses_capability_invariant"), "family_invariant",
        And(Eq(A("family_invariant", "invariant_id"), source_outcome_invariant_a),
            Or(local_target_invariant, inherited_target_invariant),
            Or(local_target_outcome, inherited_target_outcome)))
    induced_target_alignment = And(
        Eq(A("target", "role_program_provenance"),
           L("receipt_verified_target_history")),
        _verified_procedure_history("target", "family_observed_target"))
    measured_target_alignment = And(
        Eq(A("target", "role_program_provenance"),
           L("sink_measured_action_profiles")),
        _measured_profile_coverage("pol", "target"))
    target_role_alignment = Or(
        And(Eq(A("pol", "require_measured_action_profiles_for_transfer"), L(1.0)),
            measured_target_alignment),
        And(Eq(A("pol", "require_measured_action_profiles_for_transfer"), L(0.0)),
            Or(Eq(A("pol", "require_induced_effect_evidence_for_transfer"), L(0.0)),
               induced_target_alignment)))
    return rule(
        "pl_qualify_target_binding_from_family_and_one_local_trace", OFFLINE_AREA, 41,
        "With explicit opt-in, combine two distinct-model whole-path sources and one receipt-verified target procedure containing exactly one matching normalized family window; every later action remains receipt-gated.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "binds_procedure_family", "family"],
         ["binding", "has_target_procedure", "target"]],
        And(policy_on(),
            Eq(A("pol", "source_assisted_target_qualification_enabled"), L(1.0)),
            Or(Eq(A("pol", "require_shared_capability_invariant_for_transfer"), L(0.0)),
               And(Not(Eq(source_outcome_invariant_a, L(None))),
                   Eq(source_outcome_invariant_a, source_outcome_invariant_b),
                   grounded_target)),
            Eq(A("binding", "status"), L("target_alignment_candidate")),
            Eq(A("binding", "executable"), L(False)),
            Eq(A("family", "status"), L("witnessed_candidate")),
            Eq(A("family", "witness_count"), L(2)),
            Eq(Count(A("family", "source_models")), L(2)),
            Eq(Count(A("family", "source_tasks")), L(2)),
            Eq(Count(A("family", "source_evidence_statuses")), L(2)),
            Eq(Count(A("family", "source_feedback_chain_statuses")), L(2)),
            Eq(Count(A("family", "source_trace_step_counts")), L(2)),
            Eq(Count(A("family", "source_receipt_ids")), L(2)),
            Eq(Count(A("family", "source_request_ids")), L(2)),
            Or(Eq(Count(source_receipts_a), source_trace_steps_a),
               Eq(Count(source_receipts_a), L(0))),
            Or(Eq(Count(source_receipts_b), source_trace_steps_b),
               Eq(Count(source_receipts_b), L(0))),
            Or(Eq(Count(source_requests_a), source_trace_steps_a),
               Eq(Count(source_requests_a), L(0))),
            Or(Eq(Count(source_requests_b), source_trace_steps_b),
               Eq(Count(source_requests_b), L(0))),
            Eq(A("target", "status"), L("candidate")),
            Or(Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
               And(Eq(A("target", "evidence_status"),
                      L("revision_held_out_receipts_verified")),
                   Eq(A("target", "transfer_partition_role"), L("target_held_out")))),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            _measured_profile_coverage("pol", "target"),
            _authority_scope_window_coverage(
                "pol", "target", A("binding", "matched_target_start_index"),
                A("binding", "matched_target_step_count")),
            target_role_alignment,
            _verified_procedure_history("target", "family_target"),
            Eq(A("target", "source_model_id"), A("binding", "target_model_id")),
            Not(Eq(A("target", "source_model_id"), source_model_a)),
            Not(Eq(A("target", "source_model_id"), source_model_b)),
            Not(Eq(source_model_a, source_model_b)),
            Not(Eq(source_task_a, source_task_b)),
            Or(Eq(source_evidence_a, L("whole_path_receipt_verified")),
               Eq(source_evidence_a,
                  L("revision_held_out_receipts_verified"))),
            Or(Eq(source_evidence_b, L("whole_path_receipt_verified")),
               Eq(source_evidence_b,
                  L("revision_held_out_receipts_verified"))),
            Eq(source_feedback_a, L("verified")),
            Eq(source_feedback_b, L("verified")),
            Eq(Count(matches), L(1)),
            Not(duplicate)),
        [["add_node_if_absent", "qualification", "ProcedureBindingQualification", {
            "qualification_id": T(StringConcat(L("procedure-qualification:"),
                                                A("binding", "binding_id"),
                                                L(":source-assisted-one-target"))),
            "status": "qualified_from_two_source_models_and_one_target_history",
            "binding_id": T(A("binding", "binding_id")),
            "family_id": T(A("family", "family_id")),
            "target_model_id": T(A("binding", "target_model_id")),
            "target_task_pair": T(Vec(A("target", "source_task_id"))),
            "target_match_start_pair": T(Vec(A("binding", "matched_target_start_index"))),
            "source_task_pair": T(Vec(source_task_a, source_task_b)),
            "source_model_pair": T(Vec(source_model_a, source_model_b)),
            "target_local_history_count": 1, "source_history_count": 2,
            "receipt_verified_history_count": 3,
            "provenance": "two_source_models_plus_one_target_receipt_history"}],
         ["add_edge", "agent", "has_procedure_binding_qualification", "qualification", {}],
         ["add_edge", "binding", "has_binding_qualification", "qualification", {}],
         ["add_edge", "qualification", "qualifies_binding", "binding", {}],
         ["set_attr", "binding", "status", "target_qualified"],
         ["set_attr", "binding", "binding_status", "source_family_plus_one_target_history"],
         ["set_attr", "binding", "target_independent_qualification_required", False],
         ["set_attr", "binding", "execution_eligible", True],
         ["set_attr", "binding", "executable", True]],
        batch=False)


def inherit_qualified_parent_path_to_expansion_revision_rule():
    """Reuse an exact qualified parent path on an independently qualified expansion."""
    existing = Exists(
        N("agent", "has_procedure_program_binding"), "old_binding",
        Eq(A("old_binding", "binding_id"),
           StringConcat(L("procedure-expansion-parent-path:"),
                        A("revision", "version_id"))))
    qualified_branch = Exists(
        N("agent", "has_procedure_branch_program_binding"), "branch_binding",
        And(Eq(A("branch_binding", "target_procedure_id"),
               A("revision", "procedure_id")),
            Eq(A("branch_binding", "status"), L("target_qualified")),
            Eq(A("branch_binding", "execution_eligible"), L(True)),
            Eq(A("branch_binding", "executable"), L(True))))
    return rule(
        "pl_inherit_exact_qualified_parent_path_to_expansion_revision", OFFLINE_AREA, 57,
        "Bind an expanded target revision to its parent's whole qualified path only when the revision preserves the exact linear program and its guarded branch has a separate target qualification.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "revision"],
         ["revision", "revises_procedure", "parent"],
         ["agent", "has_procedure_program_binding", "parent_binding"],
         ["parent_binding", "has_target_procedure", "parent"],
         ["parent_binding", "has_binding_qualification", "qualification"]],
        And(policy_on(),
            Eq(A("revision", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("revision", "status"), L("candidate")),
            Eq(A("revision", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("revision", "feedback_chain_status"), L("verified")),
            Eq(A("parent", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("parent", "feedback_chain_status"), L("verified")),
            Eq(A("parent_binding", "status"), L("target_qualified")),
            Eq(A("parent_binding", "execution_eligible"), L(True)),
            Eq(A("parent_binding", "executable"), L(True)),
            Eq(A("qualification", "status"), L("qualified_from_independent_target_histories")),
            Eq(A("parent_binding", "matched_target_start_index"), L(0)),
            Eq(A("parent_binding", "matched_target_step_count"), A("parent", "step_count")),
            Eq(A("revision", "step_count"), A("parent", "step_count")),
            # The candidate revision has no retained main-path steps yet.
            # Its exact program match inherits the already qualified parent's
            # path, so validate scope evidence on that parent path here. The
            # later step-retention rule carries those same scoped receipts
            # onto the revision.
            _authority_scope_window_coverage(
                "pol", "parent", L(0), A("parent", "step_count")),
            Eq(A("revision", "program_term"), A("parent", "program_term")),
            Eq(A("revision", "role_program_term"), A("parent", "role_program_term")),
            Eq(A("revision", "entry_state_key"), A("parent", "entry_state_key")),
            Eq(A("revision", "goal_state_key"), A("parent", "goal_state_key")),
            qualified_branch,
            Not(existing)),
        [["add_node_if_absent", "binding", "ProcedureProgramBinding", {
            "binding_id": T(StringConcat(L("procedure-expansion-parent-path:"),
                                         A("revision", "version_id"))),
            "status": "target_qualified", "binding_status": "expanded_parent_path_qualified",
            "target_procedure_id": T(A("revision", "procedure_id")),
            "target_model_id": T(A("revision", "source_model_id")),
            "target_task_id": T(A("revision", "source_task_id")),
            "matched_target_start_index": 0,
            "matched_target_step_count": T(A("revision", "step_count")),
            "execution_eligible": True, "executable": True,
            "provenance": "exact_parent_path_plus_target_qualified_expansion_branch"}],
         ["add_edge", "agent", "has_procedure_program_binding", "binding", {}],
         ["add_edge", "binding", "has_target_procedure", "revision", {}],
         ["add_edge", "binding", "inherits_parent_path_binding", "parent_binding", {}],
         ["add_node_if_absent", "revision_qualification", "ProcedureBindingQualification", {
            "qualification_id": T(StringConcat(L("qualification:"),
                                                A("revision", "version_id"))),
            "status": "qualified_parent_path_and_target_branch",
            "binding_id": T(StringConcat(L("procedure-expansion-parent-path:"),
                                         A("revision", "version_id"))),
            "target_model_id": T(A("revision", "source_model_id")),
            "provenance": "exact_parent_path_plus_target_qualified_expansion_branch"}],
         ["add_edge", "agent", "has_procedure_binding_qualification",
          "revision_qualification", {}],
         ["add_edge", "binding", "has_binding_qualification", "revision_qualification", {}],
         ["add_edge", "revision_qualification", "qualifies_binding", "binding", {}],
         ["add_edge", "revision_qualification", "inherits_parent_qualification",
          "qualification", {}]],
        batch=False)


def _procedure_step(index):
    return IndexAt(A("target", "program_term"), index)


def _procedure_step_record(index):
    steps = N("target", "has_procedure_step")
    matching = FilterList(
        steps, "scoped_main_step",
        Eq(A("scoped_main_step", "step_index"),
           {"type": "Plus", "items": [index, L(1)]}))
    return IndexAt(matching, L(0))


def _procedure_branch_step_record(index):
    steps = N("target", "has_recovery_branch_step")
    matching = FilterList(
        steps, "scoped_branch_step",
        Eq(A("scoped_branch_step", "branch_step_index"), index))
    return IndexAt(matching, L(0))


def _computed_attr(node, key):
    return {"type": "Attr", "node": node, "key": key}


def _binding_window_start(binding):
    stored = A(binding, "matched_target_start_index")
    return IfThenElse(is_none(stored), L(0), stored)


def _binding_window_count(binding, target):
    stored = A(binding, "matched_target_step_count")
    return IfThenElse(is_none(stored), A(target, "step_count"), stored)


def _binding_window_end(binding, target):
    return {"type": "Minus", "a": {
        "type": "Plus", "items": [_binding_window_start(binding),
                                      _binding_window_count(binding, target)]},
        "b": L(1)}


def _step_field(step, index):
    return IndexAt(step, L(index))


def _unique_operation_reflex(operation, reflex="reflex"):
    duplicate = Exists(N("agent", "has_reflex"), "other_reflex",
                       And(Eq(A("other_reflex", "name"), operation),
                           Not(Eq(V("other_reflex"), V(reflex)))))
    return And(Eq(A(reflex, "name"), operation), Not(duplicate))


def _unresolved_operation_reflex(operation):
    missing = Not(Exists(N("agent", "has_reflex"), "available_reflex",
                          Eq(A("available_reflex", "name"), operation)))
    duplicate = Exists(
        N("agent", "has_reflex"), "reflex_a",
        Exists(N("agent", "has_reflex"), "reflex_b",
               And(Eq(A("reflex_a", "name"), operation),
                   Eq(A("reflex_b", "name"), operation),
                   Not(Eq(V("reflex_a"), V("reflex_b"))))),
    )
    return Or(missing, duplicate)


def _duplicate_bound_receipt_authorization():
    duplicate = Exists(
        N("action", "has_action_authorization"), "other_authorization",
        And(Eq(A("other_authorization", "status"), L("consumed")),
            Eq(A("other_authorization", "request_id"), A("action", "request_id")),
            Eq(A("other_authorization", "action_key"), A("action", "action_key")),
            Eq(A("other_authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("other_authorization", "source_epoch"), A("action", "source_epoch")),
            Not(Eq(V("other_authorization"), V("authorization")))),
    )
    return duplicate


def _duplicate_bound_receipt_observation():
    duplicate = Exists(
        N("action", "has_procedure_action_observation"), "other_observation",
        And(Eq(A("other_observation", "status"), L("verified")),
            Eq(A("other_observation", "action_request_id"), A("action", "request_id")),
            Eq(A("other_observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("other_observation", "source_epoch"), A("action", "source_epoch")),
            Not(Eq(V("other_observation"), V("observation")))),
    )
    return duplicate


def initialize_bound_procedure_call_rule():
    first_index = _binding_window_start("binding")
    window_count = _binding_window_count("binding", "target")
    last_index = _binding_window_end("binding", "target")
    first = _procedure_step(first_index)
    first_scope_step = _procedure_step_record(first_index)
    operation = _step_field(first, 2)
    last = _procedure_step(last_index)
    return rule(
        "pl_start_qualified_procedure_call", ONLINE_AREA, 40,
        "Start a parent-requested qualified target procedure only when its entry and goal bindings match the selected target program and its first operation resolves to one reflex.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "calls_through_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["agent", "has_reflex", "reflex"]],
        And(policy_on(), Eq(A("call", "status"), L("pending")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("binding", "execution_eligible"), L(True)),
            Eq(A("binding", "executable"), L(True)),
            Gt(window_count, L(0)),
            Lt(last_index, A("target", "step_count")),
            Or(Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
               Eq(A("target", "evidence_status"),
                  L("revision_held_out_receipts_verified"))),
            Eq(A("call", "entry_state_key"), _step_field(first, 3)),
            Eq(A("call", "goal_state_key"), _step_field(last, 4)),
            _unique_operation_reflex(operation)),
        [["add_node_if_absent", "invocation", "ProcedureExecutionInvocation", {
            "invocation_id": T(StringConcat(L("procedure-execution:"),
                                            A("call", "call_id"))),
            "status": "active", "current_step_index": T(first_index),
            "verified_step_count": 0,
            "source_epoch": T(A("call", "source_epoch")),
            "binding_id": T(A("binding", "binding_id")),
            "procedure_id": T(A("target", "procedure_id")),
            "step_count": T(window_count),
            "terminal_step_index": T(last_index),
            "goal_state_key": T(A("call", "goal_state_key"))}],
         ["add_edge", "call", "has_procedure_execution", "invocation", {}],
         ["add_edge", "invocation", "uses_procedure_binding", "binding", {}],
         ["add_edge", "invocation", "executes_target_procedure", "target", {}],
         ["set_attr", "call", "status", "running"],
         ["add_node_if_absent", "first_action", "ActionRequest", {
            "request_id": T(StringConcat(L("procedure-call:"),
                                         A("call", "call_id"), L(":"),
                                         ToJsonString(first_index))),
            "status": "selected", "candidate_provenance": "procedure_binding",
            "procedure_branch": False,
            "procedure_call_id": T(A("call", "call_id")),
            "observation_status": "not_observed",
            "task_context_id": T(A("call", "task_context_id")),
            "source_epoch": T(A("call", "source_epoch")),
            "action_key": T(operation),
            "sink_route": T(A("reflex", "response")),
            "authority_scope_required": T(Eq(
                A("pol", "require_authority_scope_for_transfer"), L(1.0))),
            "authority_scope_token": T(_computed_attr(
                first_scope_step, "authority_scope_token")),
            "precondition_state_key": T(_step_field(first, 3)),
            "expected_state_key": T(_step_field(first, 4)),
            "procedure_step_index": T(first_index)}],
         ["add_edge", "agent", "has_action_request", "first_action", {}],
         ["add_edge", "call", "has_action_request", "first_action", {}],
         ["add_edge", "invocation", "has_pending_action", "first_action", {}],
         ["add_edge", "first_action", "has_procedure_execution", "invocation", {}]],
        batch=False)


def _goal_compatible_retrieval_binding(call, binding, target):
    first_index = _binding_window_start(binding)
    window_count = _binding_window_count(binding, target)
    last_index = _binding_window_end(binding, target)
    first = _procedure_step(first_index)
    last = _procedure_step(last_index)
    return And(
        Not(is_none(A(call, "target_model_id"))),
        Eq(A(call, "target_model_id"), A(binding, "target_model_id")),
        Eq(A(binding, "target_model_id"), A(target, "source_model_id")),
        Eq(A(binding, "status"), L("target_qualified")),
        Eq(A(binding, "execution_eligible"), L(True)),
        Eq(A(binding, "executable"), L(True)),
        Or(Eq(A(target, "evidence_status"), L("whole_path_receipt_verified")),
           Eq(A(target, "evidence_status"),
              L("revision_held_out_receipts_verified"))),
        Gt(window_count, L(0)), Lt(last_index, A(target, "step_count")),
        Eq(A(call, "entry_state_key"), _step_field(first, 3)),
        Eq(A(call, "goal_state_key"), _step_field(last, 4)))


def _retrieval_bindings_for_target_model(call):
    return FilterList(
        N("agent", "has_procedure_program_binding"), "candidate_binding",
        And(Eq(A("candidate_binding", "target_model_id"),
               A(call, "target_model_id")),
            Eq(A("candidate_binding", "retrieval_signature_status"),
               L("receipt_verified_target_path")),
            Eq(A("candidate_binding", "status"), L("target_qualified")),
            Eq(A("candidate_binding", "execution_eligible"), L(True)),
            Eq(A("candidate_binding", "executable"), L(True))))


def _qualified_retrieval_bindings_for_model(call):
    return FilterList(
        N("agent", "has_procedure_program_binding"), "candidate_binding",
        And(Eq(A("candidate_binding", "target_model_id"),
               A(call, "target_model_id")),
            Eq(A("candidate_binding", "retrieval_signature_status"),
               L("receipt_verified_target_path")),
            Eq(A("candidate_binding", "retrieval_entry_state_key"),
               A(call, "entry_state_key")),
            Eq(A("candidate_binding", "retrieval_goal_state_key"),
               A(call, "goal_state_key")),
            Eq(A("candidate_binding", "status"), L("target_qualified")),
            Eq(A("candidate_binding", "execution_eligible"), L(True)),
            Eq(A("candidate_binding", "executable"), L(True))))


def materialize_retrieval_signature_for_qualified_binding_rule():
    first_index = _binding_window_start("binding")
    window_count = _binding_window_count("binding", "target")
    last_index = _binding_window_end("binding", "target")
    first = _procedure_step(first_index)
    last = _procedure_step(last_index)
    return rule(
        "pl_materialize_retrieval_signature_for_qualified_binding", ONLINE_AREA, 38,
        "Derive a call-time retrieval key from a qualified binding's receipt-verified target program and matched role window.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "has_target_procedure", "target"]],
        And(policy_on(),
            Eq(A("pol", "evidence_derived_call_binding_selection_enabled"), L(1.0)),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("binding", "execution_eligible"), L(True)),
            Eq(A("binding", "executable"), L(True)),
            Eq(A("binding", "target_model_id"), A("target", "source_model_id")),
            Or(Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
               Eq(A("target", "evidence_status"),
                  L("revision_held_out_receipts_verified"))),
            Gt(window_count, L(0)), Lt(last_index, A("target", "step_count"))),
        [["set_attr", "binding", "retrieval_entry_state_key", T(_step_field(first, 3))],
         ["set_attr", "binding", "retrieval_goal_state_key", T(_step_field(last, 4))],
         ["set_attr", "binding", "retrieval_signature_status",
          "receipt_verified_target_path"]],
        batch=False)


def retrieve_unique_procedure_binding_for_call_rule():
    no_existing_binding = Not(Exists(
        N("call", "calls_through_binding"), "existing_binding", L(True)))
    return rule(
        "pl_retrieve_unique_qualified_procedure_binding_for_call", ONLINE_AREA, 39,
        "Attach a qualified target binding only when the call's target model, entry, and goal identify exactly one executable receipt-backed procedure; leave dispatch authority to the existing per-action gate.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "has_target_procedure", "target"]],
        And(policy_on(),
            Eq(A("pol", "evidence_derived_call_binding_selection_enabled"), L(1.0)),
            Eq(A("call", "status"), L("pending")), no_existing_binding,
            _goal_compatible_retrieval_binding("call", "binding", "target"),
            Eq(Count(_qualified_retrieval_bindings_for_model("call")), L(1))),
        [["add_edge", "call", "calls_through_binding", "binding", {}],
         ["set_attr", "call", "binding_retrieval_status", "selected_unique"],
         ["set_attr", "call", "retrieval_binding_population_count",
          T(Count(N("agent", "has_procedure_program_binding")))],
         ["set_attr", "call", "retrieval_model_eligible_count",
          T(Count(_retrieval_bindings_for_target_model("call")))],
         ["set_attr", "call", "retrieval_exact_match_count",
          T(Count(_qualified_retrieval_bindings_for_model("call")))]],
        batch=False)


def abstain_ambiguous_procedure_binding_for_call_rule():
    return rule(
        "pl_abstain_ambiguous_qualified_procedure_bindings_for_call", ONLINE_AREA, 39,
        "Abstain rather than choose between multiple qualified executable bindings that match the same target model, entry, and goal.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"]],
        And(policy_on(),
            Eq(A("pol", "evidence_derived_call_binding_selection_enabled"), L(1.0)),
            Eq(A("call", "status"), L("pending")),
            Not(Exists(N("call", "calls_through_binding"),
                       "existing_binding", L(True))),
            Gt(Count(_qualified_retrieval_bindings_for_model("call")), L(1))),
        [["set_attr", "call", "status", "abstained_ambiguous_procedure_binding"],
         ["set_attr", "call", "terminal_reason", "multiple_eligible_goal_bindings"],
         ["set_attr", "call", "binding_retrieval_status", "abstained_ambiguous"],
         ["set_attr", "call", "retrieval_binding_population_count",
          T(Count(N("agent", "has_procedure_program_binding")))],
         ["set_attr", "call", "retrieval_model_eligible_count",
          T(Count(_retrieval_bindings_for_target_model("call")))],
         ["set_attr", "call", "retrieval_exact_match_count",
          T(Count(_qualified_retrieval_bindings_for_model("call")))]],
        batch=False)


def abstain_missing_procedure_retrieval_key_rule():
    return rule(
        "pl_abstain_procedure_binding_retrieval_without_target_model", ONLINE_AREA, 39,
        "Abstain from evidence-derived procedure retrieval when the call lacks a target model key.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"]],
        And(policy_on(),
            Eq(A("pol", "evidence_derived_call_binding_selection_enabled"), L(1.0)),
            Eq(A("call", "status"), L("pending")),
            Not(Exists(N("call", "calls_through_binding"),
                       "existing_binding", L(True))),
            is_none(A("call", "target_model_id"))),
        [["set_attr", "call", "status", "abstained_missing_target_model_context"],
         ["set_attr", "call", "terminal_reason", "target_model_id_required_for_binding_retrieval"],
         ["set_attr", "call", "binding_retrieval_status", "abstained_missing_model_key"],
         ["set_attr", "call", "retrieval_binding_population_count",
          T(Count(N("agent", "has_procedure_program_binding")))],
         ["set_attr", "call", "retrieval_model_eligible_count", 0],
         ["set_attr", "call", "retrieval_exact_match_count", 0]],
        batch=False)


def abstain_no_eligible_procedure_binding_for_call_rule():
    return rule(
        "pl_abstain_call_without_eligible_goal_procedure_binding", ONLINE_AREA, 39,
        "Abstain explicitly when no qualified executable procedure binding matches the requested target model, entry, and goal.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"]],
        And(policy_on(),
            Eq(A("pol", "evidence_derived_call_binding_selection_enabled"), L(1.0)),
            Eq(A("call", "status"), L("pending")),
            Not(Exists(N("call", "calls_through_binding"),
                       "existing_binding", L(True))),
            Not(is_none(A("call", "target_model_id"))),
            Eq(Count(_retrieval_bindings_for_target_model("call")), L(0))),
        [["set_attr", "call", "status", "abstained_no_eligible_procedure_binding"],
         ["set_attr", "call", "terminal_reason", "no_qualified_binding_matches_target_model"],
         ["set_attr", "call", "binding_retrieval_status", "abstained_no_model_candidate"],
         ["set_attr", "call", "retrieval_binding_population_count",
          T(Count(N("agent", "has_procedure_program_binding")))],
         ["set_attr", "call", "retrieval_model_eligible_count", 0],
         ["set_attr", "call", "retrieval_exact_match_count", 0]],
        batch=False)


def abstain_goal_mismatch_for_retrieved_procedure_binding_rule():
    return rule(
        "pl_abstain_call_when_unique_model_binding_does_not_match_goal", ONLINE_AREA, 39,
        "Abstain when one qualified target binding exists for the requested model but its receipt-backed signature is inconsistent with the call's entry or goal.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "has_target_procedure", "target"]],
        And(policy_on(),
            Eq(A("pol", "evidence_derived_call_binding_selection_enabled"), L(1.0)),
            Eq(A("call", "status"), L("pending")),
            Not(Exists(N("call", "calls_through_binding"),
                       "existing_binding", L(True))),
            Not(is_none(A("call", "target_model_id"))),
            Gt(Count(_retrieval_bindings_for_target_model("call")), L(0)),
            Eq(Count(_qualified_retrieval_bindings_for_model("call")), L(0)),
            Eq(A("binding", "target_model_id"), A("call", "target_model_id")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("binding", "execution_eligible"), L(True)),
            Eq(A("binding", "executable"), L(True)),
            Not(_goal_compatible_retrieval_binding("call", "binding", "target"))),
        [["set_attr", "call", "status", "abstained_no_eligible_procedure_binding"],
         ["set_attr", "call", "terminal_reason", "binding_signature_does_not_match_entry_or_goal"],
         ["set_attr", "call", "binding_retrieval_status", "abstained_signature_mismatch"],
         ["set_attr", "call", "retrieval_binding_population_count",
          T(Count(N("agent", "has_procedure_program_binding")))],
         ["set_attr", "call", "retrieval_model_eligible_count",
          T(Count(_retrieval_bindings_for_target_model("call")))],
         ["set_attr", "call", "retrieval_exact_match_count", 0]],
        batch=False)


def abstain_bound_procedure_call_without_unique_reflex_rule():
    operation = _step_field(_procedure_step(_binding_window_start("binding")), 2)
    return rule(
        "pl_abstain_call_without_unique_initial_reflex", ONLINE_AREA, 40,
        "Abstain explicitly when the first locally bound operation has no unique available reflex.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "calls_through_binding", "binding"],
         ["binding", "has_target_procedure", "target"]],
        And(policy_on(), Eq(A("call", "status"), L("pending")),
            Eq(A("binding", "status"), L("target_qualified")),
            _unresolved_operation_reflex(operation)),
        [["set_attr", "call", "status", "abstained_unresolved_initial_operation"],
         ["set_attr", "call", "terminal_reason", "missing_or_ambiguous_reflex"]],
        batch=False)


def abstain_bound_procedure_call_on_state_binding_mismatch_rule():
    first = _procedure_step(_binding_window_start("binding"))
    last = _procedure_step(_binding_window_end("binding", "target"))
    return rule(
        "pl_abstain_call_on_entry_or_goal_mismatch", ONLINE_AREA, 40,
        "Abstain when the parent call's observed entry or requested goal does not match the qualified target program.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "calls_through_binding", "binding"],
         ["binding", "has_target_procedure", "target"]],
        And(policy_on(), Eq(A("call", "status"), L("pending")),
            Eq(A("binding", "status"), L("target_qualified")),
            Or(Not(Eq(A("call", "entry_state_key"), _step_field(first, 3))),
               Not(Eq(A("call", "goal_state_key"), _step_field(last, 4))))),
        [["set_attr", "call", "status", "abstained_state_binding_mismatch"],
         ["set_attr", "call", "terminal_reason", "entry_or_goal_does_not_match_target_program"]],
        batch=False)


def advance_bound_procedure_call_rule():
    next_index = {"type": "Plus", "items": [A("invocation", "current_step_index"), L(1)]}
    next_step = _procedure_step(next_index)
    next_scope_step = _procedure_step_record(next_index)
    next_operation = _step_field(next_step, 2)
    valid_receipt = And(
        Eq(A("invocation", "status"), L("active")),
        Eq(A("action", "status"), L("emitted")),
        Eq(A("action", "candidate_provenance"), L("procedure_binding")),
        Eq(A("action", "procedure_branch"), L(False)),
        Eq(A("action", "procedure_step_index"), A("invocation", "current_step_index")),
        Eq(A("authorization", "status"), L("consumed")),
        Eq(A("authorization", "request_id"), A("action", "request_id")),
        Eq(A("authorization", "action_key"), A("action", "action_key")),
        Eq(A("authorization", "sink_route"), A("action", "sink_route")),
        Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
        Eq(A("observation", "status"), L("verified")),
        Eq(A("observation", "action_request_id"), A("action", "request_id")),
        Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
        Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
        Eq(A("observation", "observed_state_key"), A("action", "expected_state_key")),
        Eq(A("observation", "observed_state_key"), _step_field(next_step, 3)),
        Not(_duplicate_bound_receipt_authorization()),
        Not(_duplicate_bound_receipt_observation()),
    )
    return rule(
        "pl_advance_bound_procedure_on_verified_receipt", ONLINE_AREA, 41,
        "Advance a target-bound procedure by one step only after the current action is authorized, has a matching sink receipt, and its observed effect is the next step's input state.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_reflex", "reflex"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("binding", "status"), L("target_qualified")),
            valid_receipt,
            Lte(next_index, A("invocation", "terminal_step_index")),
            _unique_operation_reflex(next_operation)),
        [["add_node_if_absent", "next_action", "ActionRequest", {
            "request_id": T(StringConcat(L("procedure-call:"), A("call", "call_id"),
                                         L(":"), ToJsonString(next_index))),
            "status": "selected", "candidate_provenance": "procedure_binding",
            "procedure_branch": False,
            "procedure_call_id": T(A("call", "call_id")),
            "observation_status": "not_observed",
            "task_context_id": T(A("call", "task_context_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "action_key": T(next_operation),
            "sink_route": T(A("reflex", "response")),
            "authority_scope_required": T(Eq(
                A("pol", "require_authority_scope_for_transfer"), L(1.0))),
            "authority_scope_token": T(_computed_attr(
                next_scope_step, "authority_scope_token")),
            "precondition_state_key": T(_step_field(next_step, 3)),
            "expected_state_key": T(_step_field(next_step, 4)),
            "procedure_step_index": T(next_index)}],
         ["add_edge", "agent", "has_action_request", "next_action", {}],
         ["add_edge", "call", "has_action_request", "next_action", {}],
         ["add_edge", "invocation", "has_pending_action", "next_action", {}],
         ["add_edge", "next_action", "has_procedure_execution", "invocation", {}],
         ["add_edge", "next_action", "has_parent_action_receipt", "observation", {}],
         ["add_edge", "agent", "has_verified_procedure_action", "action", {}],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "current_step_index", T(next_index)],
         ["set_attr", "invocation", "verified_step_count",
          T({"type": "Plus", "items": [A("invocation", "verified_step_count"), L(1)]})]],
        batch=False)


def halt_bound_procedure_before_unresolved_successor_rule():
    next_index = {"type": "Plus", "items": [A("invocation", "current_step_index"), L(1)]}
    next_step = _procedure_step(next_index)
    next_operation = _step_field(next_step, 2)
    return rule(
        "pl_halt_call_before_unresolved_successor", ONLINE_AREA, 41,
        "Halt after a verified step when its feedback state cannot bind the next input or the next operation has no unique reflex.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("invocation", "status"), L("active")),
            Lte(next_index, A("invocation", "terminal_step_index")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("action", "procedure_step_index"), A("invocation", "current_step_index")),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "observed_state_key"), A("action", "expected_state_key")),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation()),
            Or(Not(Eq(A("observation", "observed_state_key"),
                      _step_field(next_step, 3))),
               _unresolved_operation_reflex(next_operation))),
        [["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "status", "halted"],
         ["set_attr", "call", "status", "halted_unresolved_successor"],
         ["set_attr", "call", "terminal_reason", "feedback_or_reflex_binding_failed"]],
        batch=False)


def issue_guarded_recovery_branch_rule():
    branch_step = IndexAt(A("target", "recovery_branch_program_term"), L(0))
    branch_scope_step = _procedure_branch_step_record(L(0))
    last_branch_step = IndexAt(
        A("target", "recovery_branch_program_term"),
        {"type": "Minus", "a": Count(A("target", "recovery_branch_program_term")),
         "b": L(1)})
    branch_action = _step_field(branch_step, 2)
    branch_family_qualified = Exists(
        N("agent", "has_procedure_branch_program_binding"), "branch_binding",
        And(Eq(A("branch_binding", "target_procedure_id"), A("target", "procedure_id")),
            Eq(A("branch_binding", "status"), L("target_qualified")),
            Eq(A("branch_binding", "execution_eligible"), L(True)),
            Eq(A("branch_binding", "executable"), L(True))))
    branch_locally_qualified = Exists(
        N("agent", "has_procedure_branch_program_binding"), "local_branch_binding",
        And(Eq(A("local_branch_binding", "target_procedure_id"),
               A("target", "procedure_id")),
            Eq(A("local_branch_binding", "status"), L("target_qualified")),
            Eq(A("local_branch_binding", "binding_status"),
               L("independently_qualified_local_branch")),
            Eq(A("local_branch_binding", "execution_eligible"), L(True)),
            Eq(A("local_branch_binding", "executable"), L(True))))
    return rule(
        "pl_issue_heldout_qualified_recovery_branch", ONLINE_AREA, 41,
        "Issue a qualified recovery operation only when the current verified receipt observed the branch's recorded guard state.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["invocation", "executes_target_procedure", "target"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_reflex", "reflex"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("invocation", "status"), L("active")),
            Or(Eq(A("target", "revision_kind"), L("expand_guarded_recovery_branch")),
               And(Eq(A("target", "revision_kind"), L("simplify_remove_step")),
                   Not(Eq(A("target", "recovery_branch_step_index"), L(None))))),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("action", "procedure_step_index"), A("invocation", "current_step_index")),
            Eq(A("action", "procedure_step_index"), A("target", "recovery_branch_step_index")),
            Gt(Count(A("target", "recovery_branch_program_term")), L(0)),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "observed_state_key"), A("target", "recovery_branch_guard_state")),
            Eq(_step_field(branch_step, 3), A("target", "recovery_branch_guard_state")),
            Eq(_step_field(last_branch_step, 4), A("target", "recovery_branch_resume_state")),
            IfThenElse(Eq(A("pol", "branch_transfer_enabled"), L(1.0)),
                       Or(branch_family_qualified, branch_locally_qualified), L(True)),
            Lt(A("invocation", "current_step_index"),
               A("invocation", "terminal_step_index")),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation()),
            _unique_operation_reflex(branch_action)),
        [["add_node_if_absent", "branch_action", "ActionRequest", {
            "request_id": T(StringConcat(L("procedure-call:"), A("call", "call_id"),
                                         L(":recovery:"), ToJsonString(
                                             A("action", "procedure_step_index")),
                                         L(":"), ToJsonString(
                                             A("invocation", "recovery_branch_cursor")))),
            "status": "selected", "candidate_provenance": "procedure_binding",
            "procedure_branch": True, "recovery_branch_cursor": 0,
            "procedure_call_id": T(A("call", "call_id")),
            "observation_status": "not_observed",
            "task_context_id": T(A("call", "task_context_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "action_key": T(branch_action),
            "authority_scope_required": T(Eq(
                A("pol", "require_authority_scope_for_transfer"), L(1.0))),
            "authority_scope_token": T(_computed_attr(
                branch_scope_step, "authority_scope_token")),
            "sink_route": T(A("reflex", "response")),
            "precondition_state_key": T(_step_field(branch_step, 3)),
            "expected_state_key": T(_step_field(branch_step, 4)),
            "procedure_step_index": T(A("action", "procedure_step_index"))}],
         ["add_edge", "agent", "has_action_request", "branch_action", {}],
         ["add_edge", "call", "has_action_request", "branch_action", {}],
         ["add_edge", "invocation", "has_pending_action", "branch_action", {}],
         ["add_edge", "branch_action", "has_procedure_execution", "invocation", {}],
         ["add_edge", "branch_action", "has_parent_action_receipt", "observation", {}],
         ["add_edge", "agent", "has_verified_procedure_action", "action", {}],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["del_edge", "agent", "has_action_request", "action"],
        ["set_attr", "invocation", "branch_status", "recovery_pending"],
         ["set_attr", "invocation", "recovery_branch_cursor", 0]],
        batch=False)


def continue_guarded_recovery_branch_rule():
    last_cursor = {"type": "Minus", "a": Count(A("target", "recovery_branch_program_term")),
                   "b": L(1)}
    next_cursor = {"type": "Plus", "items": [A("invocation", "recovery_branch_cursor"), L(1)]}
    current_step = IndexAt(A("target", "recovery_branch_program_term"),
                           A("invocation", "recovery_branch_cursor"))
    next_step = IndexAt(A("target", "recovery_branch_program_term"), next_cursor)
    next_scope_step = _procedure_branch_step_record(next_cursor)
    next_operation = _step_field(next_step, 2)
    valid_receipt = And(
        Eq(A("invocation", "status"), L("active")),
        Eq(A("action", "status"), L("emitted")),
        Eq(A("action", "procedure_branch"), L(True)),
        Eq(A("action", "procedure_step_index"), A("invocation", "current_step_index")),
        Eq(A("action", "recovery_branch_cursor"), A("invocation", "recovery_branch_cursor")),
        Eq(A("authorization", "status"), L("consumed")),
        Eq(A("authorization", "request_id"), A("action", "request_id")),
        Eq(A("authorization", "action_key"), A("action", "action_key")),
        Eq(A("authorization", "sink_route"), A("action", "sink_route")),
        Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
        Eq(A("observation", "status"), L("verified")),
        Eq(A("observation", "action_request_id"), A("action", "request_id")),
        Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
        Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
        Eq(A("observation", "observed_state_key"), A("action", "expected_state_key")),
        Eq(A("action", "action_key"), _step_field(current_step, 2)),
        Eq(A("action", "expected_state_key"), _step_field(current_step, 4)),
        Not(_duplicate_bound_receipt_authorization()),
        Not(_duplicate_bound_receipt_observation()),
    )
    return rule(
        "pl_continue_multi_step_recovery_branch", ONLINE_AREA, 41,
        "Advance the branch cursor only on a matching receipt and verified effect, then dispatch the next planned branch operation.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_reflex", "reflex"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("invocation", "branch_status"), L("recovery_pending")),
            Lt(A("invocation", "recovery_branch_cursor"), last_cursor),
            valid_receipt,
            Lt(next_cursor, Count(A("target", "recovery_branch_program_term"))),
            Eq(_step_field(next_step, 3), A("observation", "observed_state_key")),
            _unique_operation_reflex(next_operation)),
        [["add_node_if_absent", "next_action", "ActionRequest", {
            "request_id": T(StringConcat(L("procedure-call:"), A("call", "call_id"),
                                         L(":recovery:"), ToJsonString(
                                             A("invocation", "current_step_index")),
                                         L(":"), ToJsonString(next_cursor))),
            "status": "selected", "candidate_provenance": "procedure_binding",
            "procedure_branch": True, "observation_status": "not_observed",
            "procedure_call_id": T(A("call", "call_id")),
            "task_context_id": T(A("call", "task_context_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "action_key": T(next_operation), "sink_route": T(A("reflex", "response")),
            "authority_scope_required": T(Eq(
                A("pol", "require_authority_scope_for_transfer"), L(1.0))),
            "authority_scope_token": T(_computed_attr(
                next_scope_step, "authority_scope_token")),
            "precondition_state_key": T(_step_field(next_step, 3)),
            "expected_state_key": T(_step_field(next_step, 4)),
            "procedure_step_index": T(A("invocation", "current_step_index")),
            "recovery_branch_cursor": T(next_cursor)}],
         ["add_edge", "agent", "has_action_request", "next_action", {}],
         ["add_edge", "call", "has_action_request", "next_action", {}],
         ["add_edge", "invocation", "has_pending_action", "next_action", {}],
         ["add_edge", "next_action", "has_procedure_execution", "invocation", {}],
         ["add_edge", "next_action", "has_parent_action_receipt", "observation", {}],
         ["add_edge", "agent", "has_verified_procedure_action", "action", {}],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "recovery_branch_cursor", T(next_cursor)]],
        batch=False)


def resume_parent_after_guarded_recovery_branch_rule():
    last_cursor = {"type": "Minus", "a": Count(A("target", "recovery_branch_program_term")),
                   "b": L(1)}
    last_branch_step = IndexAt(A("target", "recovery_branch_program_term"), last_cursor)
    next_index = {"type": "Plus", "items": [A("invocation", "current_step_index"), L(1)]}
    next_step = _procedure_step(next_index)
    next_scope_step = _procedure_step_record(next_index)
    next_operation = _step_field(next_step, 2)
    valid_receipt = And(
        Eq(A("invocation", "status"), L("active")),
        Eq(A("action", "status"), L("emitted")),
        Eq(A("action", "procedure_branch"), L(True)),
        Eq(A("action", "procedure_step_index"), A("invocation", "current_step_index")),
        Eq(A("action", "recovery_branch_cursor"), A("invocation", "recovery_branch_cursor")),
        Eq(A("authorization", "status"), L("consumed")),
        Eq(A("authorization", "request_id"), A("action", "request_id")),
        Eq(A("authorization", "action_key"), A("action", "action_key")),
        Eq(A("authorization", "sink_route"), A("action", "sink_route")),
        Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
        Eq(A("observation", "status"), L("verified")),
        Eq(A("observation", "action_request_id"), A("action", "request_id")),
        Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
        Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
        Eq(A("observation", "observed_state_key"), A("action", "expected_state_key")),
        Eq(A("action", "action_key"), _step_field(last_branch_step, 2)),
        Eq(A("action", "expected_state_key"), _step_field(last_branch_step, 4)),
        Eq(A("observation", "observed_state_key"), A("target", "recovery_branch_resume_state")),
        Eq(_step_field(last_branch_step, 4), A("target", "recovery_branch_resume_state")),
        Not(_duplicate_bound_receipt_authorization()),
        Not(_duplicate_bound_receipt_observation()),
    )
    return rule(
        "pl_resume_parent_program_after_verified_recovery_branch", ONLINE_AREA, 41,
        "Resume the parent procedure only after the final branch step has a matching receipt and verified effect at the recorded resume state.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_reflex", "reflex"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("invocation", "branch_status"), L("recovery_pending")),
            Eq(A("invocation", "recovery_branch_cursor"), last_cursor),
            valid_receipt,
            Lte(next_index, A("invocation", "terminal_step_index")),
            _unique_operation_reflex(next_operation)),
        [["add_node_if_absent", "next_action", "ActionRequest", {
            "request_id": T(StringConcat(L("procedure-call:"), A("call", "call_id"),
                                         L(":"), ToJsonString(next_index))),
            "status": "selected", "candidate_provenance": "procedure_binding",
            "procedure_branch": False, "observation_status": "not_observed",
            "procedure_call_id": T(A("call", "call_id")),
            "task_context_id": T(A("call", "task_context_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "action_key": T(next_operation), "sink_route": T(A("reflex", "response")),
            "authority_scope_required": T(Eq(
                A("pol", "require_authority_scope_for_transfer"), L(1.0))),
            "authority_scope_token": T(_computed_attr(
                next_scope_step, "authority_scope_token")),
            "precondition_state_key": T(_step_field(next_step, 3)),
            "expected_state_key": T(_step_field(next_step, 4)),
            "procedure_step_index": T(next_index)}],
         ["add_edge", "agent", "has_action_request", "next_action", {}],
         ["add_edge", "call", "has_action_request", "next_action", {}],
         ["add_edge", "invocation", "has_pending_action", "next_action", {}],
         ["add_edge", "next_action", "has_procedure_execution", "invocation", {}],
         ["add_edge", "next_action", "has_parent_action_receipt", "observation", {}],
         ["add_edge", "agent", "has_verified_procedure_action", "action", {}],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "current_step_index", T(next_index)],
         ["set_attr", "invocation", "verified_step_count",
          T({"type": "Plus", "items": [A("invocation", "verified_step_count"), L(1)]})],
         ["set_attr", "invocation", "branch_status", "resumed"]],
        batch=False)

def complete_bound_procedure_call_rule():
    last_index = A("invocation", "terminal_step_index")
    last_step = _procedure_step(last_index)
    return rule(
        "pl_complete_bound_procedure_on_terminal_receipt", ONLINE_AREA, 42,
        "Complete the parent call only when the final target step has its matching consumed authorization, receipt, and observed goal state.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("invocation", "current_step_index"), last_index),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("action", "procedure_step_index"), last_index),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "observed_state_key"), A("action", "expected_state_key")),
            Eq(A("observation", "observed_state_key"), _step_field(last_step, 4)),
            Eq(A("observation", "observed_state_key"), A("call", "goal_state_key")),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation())),
        [["set_attr", "invocation", "status", "completed"],
         ["set_attr", "invocation", "verified_step_count", T(A("invocation", "step_count"))],
         ["add_edge", "agent", "has_verified_procedure_action", "action", {}],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "call", "status", "completed"],
         ["set_attr", "call", "completion_receipt_id", T(A("action", "sink_receipt_id"))]],
        batch=False)


def halt_failed_bound_procedure_rule():
    branch_step = IndexAt(A("target", "recovery_branch_program_term"), L(0))
    last_branch_step = IndexAt(
        A("target", "recovery_branch_program_term"),
        {"type": "Minus", "a": Count(A("target", "recovery_branch_program_term")),
         "b": L(1)})
    branch_action = _step_field(branch_step, 2)
    report_id = StringConcat(L("procedure-failure:"), A("call", "call_id"), L(":"),
                             A("action", "request_id"))
    guarded_recovery_applies = And(
        Eq(A("action", "procedure_branch"), L(False)),
        Or(Eq(A("target", "revision_kind"), L("expand_guarded_recovery_branch")),
           And(Eq(A("target", "revision_kind"), L("simplify_remove_step")),
               Not(Eq(A("target", "recovery_branch_step_index"), L(None))))),
        Eq(A("action", "procedure_step_index"), A("target", "recovery_branch_step_index")),
        Eq(A("observation", "observed_state_key"),
           A("target", "recovery_branch_guard_state")),
        Eq(_step_field(branch_step, 3), A("target", "recovery_branch_guard_state")),
        Eq(_step_field(last_branch_step, 4), A("target", "recovery_branch_resume_state")),
        Not(_unresolved_operation_reflex(branch_action)))
    qualified_parent_bindings = FilterList(
        N("agent", "has_procedure_program_binding"), "fallback_parent_binding",
        And(Eq(A("fallback_parent_binding", "target_procedure_id"),
               A("parent", "procedure_id")),
            Eq(A("fallback_parent_binding", "target_model_id"),
               A("binding", "target_model_id")),
            Eq(A("fallback_parent_binding", "binding_status"),
               L("independently_qualified_local_procedure")),
            Eq(A("fallback_parent_binding", "status"), L("target_qualified")),
            Eq(A("fallback_parent_binding", "execution_eligible"), L(True)),
            Eq(A("fallback_parent_binding", "executable"), L(True))))
    state_preserving_fallback_is_safe = Exists(
        N("target", "revises_procedure"), "parent", And(
        Eq(A("call", "allow_parent_fallback_on_no_change"), L(True)),
        Eq(A("target", "revision_kind"), L("simplify_remove_step")),
        Eq(A("action", "procedure_step_index"), L(0)),
        Eq(A("authorization", "status"), L("consumed")),
        Eq(A("observation", "side_effect_status"), L("verified_none")),
        Eq(A("observation", "observed_state_key"),
           A("action", "precondition_state_key")),
        Not(Eq(A("observation", "observed_state_key"),
               A("action", "expected_state_key"))),
        Eq(A("parent", "evidence_status"), L("whole_path_receipt_verified")),
        Eq(A("parent", "feedback_chain_status"), L("verified")),
        Eq(A("parent", "entry_state_key"), A("call", "entry_state_key")),
        Eq(A("parent", "goal_state_key"), A("call", "goal_state_key")),
        Eq(Count(qualified_parent_bindings), L(1))))
    return rule(
        "pl_halt_bound_procedure_on_wrong_observed_effect", ONLINE_AREA, 43,
        "Halt the invocation and report failure when a consumed authorized target operation has a verified receipt but the observed state disagrees with the recorded effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_binding_qualification", "qualification"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation()),
            Not(guarded_recovery_applies),
            Not(state_preserving_fallback_is_safe),
            Not(Eq(A("observation", "observed_state_key"), A("action", "expected_state_key")))),
        [["add_node_if_absent", "report", "ProcedureFailureReport", {
            "report_id": T(report_id),
            "status": "verified_effect_mismatch_residual",
            "call_id": T(A("call", "call_id")),
            "invocation_id": T(A("invocation", "invocation_id")),
            "binding_id": T(A("binding", "binding_id")),
            "procedure_id": T(A("target", "procedure_id")),
            "version_id": T(A("target", "version_id")),
            "parent_procedure_id": T(A("target", "parent_procedure_id")),
            "task_context_id": T(A("call", "task_context_id")),
            "residual_step_index": T(A("invocation", "current_step_index")),
            "residual_action_key": T(A("action", "action_key")),
            "expected_state_key": T(A("action", "expected_state_key")),
            "last_verified_state_key": T(A("observation", "observed_state_key")),
            "failure_request_id": T(A("action", "request_id")),
            "failure_receipt_id": T(A("action", "sink_receipt_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "recovery_owner": "higher_order_planner", "executable": False,
            "provenance": "authorized_receipt_verified_effect_mismatch"}],
         ["add_edge", "agent", "has_procedure_failure_report", "report", {}],
         ["add_edge", "report", "reports_failed_call", "call", {}],
         ["add_edge", "report", "reports_failed_invocation", "invocation", {}],
         ["add_edge", "report", "reports_failed_procedure", "target", {}],
         ["add_edge", "report", "reports_failure_action", "action", {}],
         ["add_edge", "report", "has_failure_observation", "observation", {}],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "status", "halted"],
         ["set_attr", "call", "status", "failed_verified_effect_mismatch"],
         ["set_attr", "call", "failure_receipt_id", T(A("action", "sink_receipt_id"))],
         ["set_attr", "call", "residual_step_index", T(A("invocation", "current_step_index"))],
         ["set_attr", "call", "residual_action_key", T(A("action", "action_key"))],
         ["set_attr", "call", "expected_state_key", T(A("action", "expected_state_key"))],
         ["set_attr", "call", "last_verified_state_key", T(A("observation", "observed_state_key"))],
         ["set_attr", "binding", "status", "revoked_verified_failure"],
         ["set_attr", "binding", "binding_status", "revoked_verified_failure"],
         ["set_attr", "binding", "execution_eligible", False],
         ["set_attr", "binding", "executable", False],
         ["set_attr", "qualification", "status", "revoked_verified_failure"]],
        batch=False)


def reject_call_through_revoked_binding_rule():
    return rule(
        "pl_reject_call_through_revoked_procedure_binding", ONLINE_AREA, 44,
        "Reject a pending call through a binding whose receipt-verified failure revoked its execution qualification.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "calls_through_binding", "binding"]],
        And(policy_on(), Eq(A("call", "status"), L("pending")),
            Eq(A("binding", "status"), L("revoked_verified_failure"))),
        [["set_attr", "call", "status", "rejected_revoked_binding"],
         ["set_attr", "call", "terminal_reason", "verified_failure_revoked_qualification"]],
        batch=False)


def revoke_branch_binding_on_verified_branch_failure_rule():
    """Revoke only the target's cross-domain branch qualification on branch failure."""
    return rule(
        "pl_revoke_branch_transfer_binding_on_verified_failure", ONLINE_AREA, 42,
        "Revoke a target-specific branch-family qualification when its transferred recovery action has a receipt-verified wrong effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_procedure_branch_program_binding", "branch_binding"],
         ["branch_binding", "has_target_procedure", "target"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("branch_binding", "status"), L("target_qualified")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "procedure_branch"), L(True)),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation()),
            Not(Eq(A("observation", "observed_state_key"),
                   A("action", "expected_state_key"))),
            Eq(A("branch_binding", "target_procedure_id"),
               A("target", "procedure_id"))),
        [["set_attr", "branch_binding", "status", "revoked_verified_failure"],
         ["set_attr", "branch_binding", "binding_status", "revoked_verified_failure"],
         ["set_attr", "branch_binding", "execution_eligible", False],
         ["set_attr", "branch_binding", "executable", False],
         ["set_attr", "branch_binding", "revocation_receipt_id",
          T(A("action", "sink_receipt_id"))],
         ["set_attr", "branch_binding", "revocation_reason",
          "receipt_verified_branch_effect_mismatch"],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "status", "halted"],
         ["set_attr", "call", "status", "failed_verified_effect_mismatch"],
         ["set_attr", "call", "failure_receipt_id", T(A("action", "sink_receipt_id"))],
         ["set_attr", "call", "terminal_reason", "verified_branch_effect_mismatch"]],
        batch=False)


def cancel_unreleased_sibling_call_after_revocation_rule():
    return rule(
        "pl_cancel_unreleased_sibling_call_after_binding_revocation", ONLINE_AREA, 44,
        "Cancel selected actions and halt other active invocations through a binding after verified failure revokes that binding.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"]],
        And(policy_on(), Eq(A("binding", "status"), L("revoked_verified_failure")),
            Eq(A("call", "status"), L("running")),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("action", "status"), L("selected"))),
        [["set_attr", "action", "status", "cancelled_revoked_binding"],
         ["set_attr", "action", "terminal_reason", "verified_failure_revoked_binding"],
         ["del_edge", "agent", "has_action_request", "action"],
         ["del_edge", "invocation", "has_pending_action", "action"],
         ["set_attr", "invocation", "status", "halted_revoked_binding"],
         ["set_attr", "call", "status", "cancelled_revoked_binding"],
         ["set_attr", "call", "terminal_reason", "verified_failure_revoked_binding"]],
        batch=False)


def halt_bound_procedure_on_duplicate_receipt_evidence_rule():
    return rule(
        "pl_halt_call_on_duplicate_receipt_evidence", ONLINE_AREA, 43,
        "Halt when multiple consumed authorizations or verified observations claim the same action receipt.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"]],
        And(policy_on(), Eq(A("call", "status"), L("running")),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("action", "status"), L("emitted")),
            Or(_duplicate_bound_receipt_authorization(),
               _duplicate_bound_receipt_observation())),
        [["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "status", "halted_ambiguous_receipt"],
         ["set_attr", "call", "status", "halted_ambiguous_receipt"],
         ["set_attr", "call", "terminal_reason", "duplicate_receipt_evidence"]],
        batch=False)


def retry_parent_after_verified_no_change_revision_failure_rule():
    fallback_call_id = StringConcat(L("procedure-parent-fallback:"), A("call", "call_id"))
    existing = Exists(N("agent", "has_procedure_call_request"), "old_fallback",
                      Eq(A("old_fallback", "call_id"), fallback_call_id))
    qualified_parent_bindings = FilterList(
        N("agent", "has_procedure_program_binding"), "candidate_parent_binding",
        And(Eq(A("candidate_parent_binding", "target_procedure_id"),
               A("parent", "procedure_id")),
            Eq(A("candidate_parent_binding", "target_model_id"),
               A("binding", "target_model_id")),
            Eq(A("candidate_parent_binding", "binding_status"),
               L("independently_qualified_local_procedure")),
            Eq(A("candidate_parent_binding", "status"), L("target_qualified")),
            Eq(A("candidate_parent_binding", "execution_eligible"), L(True)),
            Eq(A("candidate_parent_binding", "executable"), L(True))))
    return rule(
        "pl_retry_qualified_parent_after_verified_no_change_simplification_failure",
        ONLINE_AREA, 43,
        "Restart a qualified immutable parent from the same entry only when an opt-in caller's simplified first action has a verified receipt and instrumentation confirms no external effect.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["invocation", "executes_target_procedure", "target"],
         ["target", "revises_procedure", "parent"],
         ["agent", "has_network_mode_state", "mode"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_procedure_program_binding", "parent_binding"],
         ["parent_binding", "has_target_procedure", "parent"]],
        And(policy_on(),
            Eq(A("call", "status"), L("failed_verified_effect_mismatch")),
            Eq(A("call", "allow_parent_fallback_on_no_change"), L(True)),
            Eq(A("invocation", "status"), L("halted")),
            Or(Eq(A("binding", "status"), L("revoked_verified_failure")),
               Eq(A("binding", "status"), L("target_qualified"))),
            Eq(A("target", "revision_kind"), L("simplify_remove_step")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("action", "procedure_step_index"), L(0)),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "side_effect_status"), L("verified_none")),
            Eq(A("observation", "observed_state_key"),
               A("action", "precondition_state_key")),
            Not(Eq(A("observation", "observed_state_key"),
                   A("action", "expected_state_key"))),
            Eq(A("parent_binding", "status"), L("target_qualified")),
            Eq(A("parent_binding", "binding_status"),
               L("independently_qualified_local_procedure")),
            Eq(A("parent_binding", "execution_eligible"), L(True)),
            Eq(A("parent_binding", "executable"), L(True)),
            Eq(A("parent_binding", "target_model_id"),
               A("binding", "target_model_id")),
            Eq(A("parent", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("parent", "feedback_chain_status"), L("verified")),
            Eq(A("parent", "entry_state_key"), A("call", "entry_state_key")),
            Eq(A("parent", "goal_state_key"), A("call", "goal_state_key")),
            Eq(A("call", "source_epoch"), A("mode", "epoch")),
            Eq(Count(qualified_parent_bindings), L(1)),
            Not(existing),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation())),
        [["add_node_if_absent", "fallback_call", "ProcedureCallRequest", {
            "call_id": T(fallback_call_id), "status": "pending",
            "task_context_id": T(A("call", "task_context_id")),
            "source_epoch": T(Plus(A("call", "source_epoch"), L(1.0))),
            "entry_state_key": T(A("call", "entry_state_key")),
            "goal_state_key": T(A("call", "goal_state_key")),
            "parent_fallback_from_call_id": T(A("call", "call_id")),
            "fallback_reason": "verified_state_preserving_revision_mismatch"}],
         ["add_edge", "agent", "has_procedure_call_request", "fallback_call", {}],
         ["add_edge", "fallback_call", "calls_through_binding", "parent_binding", {}],
         ["add_edge", "fallback_call", "recovers_failed_call", "call", {}],
         ["set_attr", "mode", "epoch", T(Plus(A("call", "source_epoch"), L(1.0)))],
         ["set_attr", "call", "status", "recovered_by_parent_fallback"],
         ["set_attr", "call", "parent_fallback_call_id", T(fallback_call_id)]],
        batch=False)


def retain_state_preserving_simplification_failure_for_parent_fallback_rule():
    report_id = StringConcat(L("procedure-failure:"), A("call", "call_id"), L(":"),
                             A("action", "request_id"))
    qualified_parent_bindings = FilterList(
        N("agent", "has_procedure_program_binding"), "fallback_parent_binding",
        And(Eq(A("fallback_parent_binding", "target_procedure_id"),
               A("parent", "procedure_id")),
            Eq(A("fallback_parent_binding", "target_model_id"),
               A("binding", "target_model_id")),
            Eq(A("fallback_parent_binding", "binding_status"),
               L("independently_qualified_local_procedure")),
            Eq(A("fallback_parent_binding", "status"), L("target_qualified")),
            Eq(A("fallback_parent_binding", "execution_eligible"), L(True)),
            Eq(A("fallback_parent_binding", "executable"), L(True))))
    return rule(
        "pl_preserve_contextual_simplification_failure_before_parent_fallback",
        ONLINE_AREA, 42,
        "Record a verified no-change first-step counterexample and halt only this call when its opt-in shortened procedure has exactly one qualified parent recovery path.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call"],
         ["call", "has_procedure_execution", "invocation"],
         ["invocation", "executes_target_procedure", "target"],
         ["target", "revises_procedure", "parent"],
         ["invocation", "uses_procedure_binding", "binding"],
         ["binding", "has_binding_qualification", "qualification"],
         ["call", "has_action_request", "action"],
         ["invocation", "has_pending_action", "action"],
         ["action", "has_action_authorization", "authorization"],
         ["action", "has_procedure_action_observation", "observation"],
         ["agent", "has_procedure_program_binding", "parent_binding"],
         ["parent_binding", "has_target_procedure", "parent"]],
        And(policy_on(),
            Eq(A("call", "status"), L("running")),
            Eq(A("call", "allow_parent_fallback_on_no_change"), L(True)),
            Eq(A("invocation", "status"), L("active")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("target", "revision_kind"), L("simplify_remove_step")),
            Eq(A("target", "entry_state_key"), A("call", "entry_state_key")),
            Eq(A("target", "goal_state_key"), A("call", "goal_state_key")),
            Eq(A("action", "status"), L("emitted")),
            Eq(A("action", "candidate_provenance"), L("procedure_binding")),
            Eq(A("action", "procedure_branch"), L(False)),
            Eq(A("action", "procedure_step_index"), L(0)),
            Eq(A("authorization", "status"), L("consumed")),
            Eq(A("authorization", "request_id"), A("action", "request_id")),
            Eq(A("authorization", "action_key"), A("action", "action_key")),
            Eq(A("authorization", "sink_route"), A("action", "sink_route")),
            Eq(A("authorization", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "status"), L("verified")),
            Eq(A("observation", "action_request_id"), A("action", "request_id")),
            Eq(A("observation", "sink_receipt_id"), A("action", "sink_receipt_id")),
            Eq(A("observation", "source_epoch"), A("action", "source_epoch")),
            Eq(A("observation", "side_effect_status"), L("verified_none")),
            Eq(A("observation", "observed_state_key"),
               A("action", "precondition_state_key")),
            Not(Eq(A("observation", "observed_state_key"),
                   A("action", "expected_state_key"))),
            Eq(A("parent", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("parent", "feedback_chain_status"), L("verified")),
            Eq(A("parent", "entry_state_key"), A("call", "entry_state_key")),
            Eq(A("parent", "goal_state_key"), A("call", "goal_state_key")),
            Eq(A("parent_binding", "status"), L("target_qualified")),
            Eq(A("parent_binding", "execution_eligible"), L(True)),
            Eq(A("parent_binding", "executable"), L(True)),
            Eq(Count(qualified_parent_bindings), L(1)),
            Not(_duplicate_bound_receipt_authorization()),
            Not(_duplicate_bound_receipt_observation())),
        [["add_node_if_absent", "report", "ProcedureFailureReport", {
            "report_id": T(report_id),
            "status": "verified_state_preserving_revision_mismatch",
            "call_id": T(A("call", "call_id")),
            "invocation_id": T(A("invocation", "invocation_id")),
            "binding_id": T(A("binding", "binding_id")),
            "procedure_id": T(A("target", "procedure_id")),
            "version_id": T(A("target", "version_id")),
            "parent_procedure_id": T(A("parent", "procedure_id")),
            "task_context_id": T(A("call", "task_context_id")),
            "residual_step_index": 0,
            "residual_action_key": T(A("action", "action_key")),
            "expected_state_key": T(A("action", "expected_state_key")),
            "last_verified_state_key": T(A("observation", "observed_state_key")),
            "failure_request_id": T(A("action", "request_id")),
            "failure_receipt_id": T(A("action", "sink_receipt_id")),
            "source_epoch": T(A("action", "source_epoch")),
            "recovery_owner": "higher_order_planner", "executable": False,
            "provenance": "authorized_receipt_verified_no_change_with_parent_fallback"}],
         ["add_edge", "agent", "has_procedure_failure_report", "report", {}],
         ["add_edge", "report", "reports_failed_call", "call", {}],
         ["add_edge", "report", "reports_failed_invocation", "invocation", {}],
         ["add_edge", "report", "reports_failed_procedure", "target", {}],
         ["add_edge", "report", "reports_failure_action", "action", {}],
         ["add_edge", "report", "has_failure_observation", "observation", {}],
         ["del_edge", "agent", "has_action_request", "action"],
         ["set_attr", "invocation", "status", "halted"],
         ["set_attr", "call", "status", "failed_verified_effect_mismatch"],
         ["set_attr", "call", "failure_receipt_id", T(A("action", "sink_receipt_id"))],
         ["set_attr", "call", "residual_step_index", 0],
         ["set_attr", "call", "residual_action_key", T(A("action", "action_key"))],
         ["set_attr", "call", "expected_state_key", T(A("action", "expected_state_key"))],
         ["set_attr", "call", "last_verified_state_key",
          T(A("observation", "observed_state_key"))]],
        batch=False)


def propose_procedure_expansion_from_repeated_counterexamples_rule():
    proposal_id = StringConcat(L("procedure-expansion:"), A("target", "procedure_id"),
                               L(":"), A("action_a", "procedure_step_index"),
                               L(":"), A("observation_a", "observed_state_key"))
    return rule(
        "pl_propose_guarded_expansion_from_repeated_verified_counterexamples",
        OFFLINE_AREA, 44,
        "Propose a guarded recovery branch after the same unexpected verified effect recurs at the same step in distinct target task contexts.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_call_request", "call_a"],
         ["agent", "has_procedure_call_request", "call_b"],
         ["call_a", "has_procedure_execution", "invocation_a"],
         ["call_b", "has_procedure_execution", "invocation_b"],
         ["invocation_a", "uses_procedure_binding", "binding"],
         ["invocation_b", "uses_procedure_binding", "binding"],
         ["binding", "has_target_procedure", "target"],
         ["call_a", "has_action_request", "action_a"],
         ["call_b", "has_action_request", "action_b"],
         ["action_a", "has_action_authorization", "authorization_a"],
         ["action_b", "has_action_authorization", "authorization_b"],
         ["action_a", "has_procedure_action_observation", "observation_a"],
         ["action_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(), Eq(A("call_a", "status"), L("failed_verified_effect_mismatch")),
            Eq(A("call_b", "status"), L("failed_verified_effect_mismatch")),
            Eq(A("invocation_a", "status"), L("halted")),
            Eq(A("invocation_b", "status"), L("halted")),
            Eq(A("authorization_a", "status"), L("consumed")),
            Eq(A("authorization_b", "status"), L("consumed")),
            Eq(A("authorization_a", "request_id"), A("action_a", "request_id")),
            Eq(A("authorization_b", "request_id"), A("action_b", "request_id")),
            Eq(A("observation_a", "status"), L("verified")),
            Eq(A("observation_b", "status"), L("verified")),
            Eq(A("observation_a", "sink_receipt_id"), A("action_a", "sink_receipt_id")),
            Eq(A("observation_b", "sink_receipt_id"), A("action_b", "sink_receipt_id")),
            Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
            Eq(A("action_a", "procedure_step_index"), A("action_b", "procedure_step_index")),
            Lt(A("action_a", "procedure_step_index"),
               {"type": "Minus", "a": A("target", "step_count"), "b": L(1)}),
            Eq(A("observation_a", "observed_state_key"),
               A("observation_b", "observed_state_key")),
            Eq(A("action_a", "expected_state_key"), A("action_b", "expected_state_key")),
            Not(Eq(A("observation_a", "observed_state_key"),
                   A("action_a", "expected_state_key"))),
            Not(Eq(A("call_a", "task_context_id"), A("call_b", "task_context_id"))),
            Lt(V("call_a"), V("call_b"))),
        [["add_node_if_absent", "proposal", "ProcedureRevisionProposal", {
            "proposal_id": T(proposal_id),
            "status": "unassessed_counterexample_candidate",
            "revision_kind": "expand_guarded_recovery_branch",
            "parent_procedure_id": T(A("target", "procedure_id")),
            "parent_binding_id": T(A("binding", "binding_id")),
            "step_index": T(A("action_a", "procedure_step_index")),
            "expected_state_key": T(A("action_a", "expected_state_key")),
            "counterexample_state_key": T(A("observation_a", "observed_state_key")),
            "task_context_pair": T(Vec(A("call_a", "task_context_id"),
                                        A("call_b", "task_context_id"))),
            "failure_receipt_pair": T(Vec(A("action_a", "sink_receipt_id"),
                                           A("action_b", "sink_receipt_id"))),
            "proposed_branch_target": "planner_recovery_required",
            "promotion_status": "requires_held_out_success_evidence",
            "executable": False,
            "provenance": "repeated_distinct_context_receipt_counterexamples"}],
         ["add_edge", "agent", "has_procedure_revision_proposal", "proposal", {}],
         ["add_edge", "proposal", "revises_procedure_binding", "binding", {}],
         ["add_edge", "proposal", "revises_target_procedure", "target", {}],
         ["add_edge", "proposal", "motivated_by_action_receipt", "action_a", {}],
         ["add_edge", "proposal", "motivated_by_action_receipt", "action_b", {}]],
        batch=False)


def propose_procedure_expansion_across_revoked_bindings_rule():
    proposal_id = StringConcat(L("procedure-expansion-cross-binding:"),
                               A("report_a", "procedure_id"), L(":"),
                               A("report_a", "residual_step_index"), L(":"),
                               A("report_a", "last_verified_state_key"))
    existing = Exists(N("agent", "has_procedure_revision_proposal"), "old",
                      Eq(A("old", "proposal_id"), proposal_id))
    return rule(
        "pl_propose_guarded_expansion_from_cross_binding_failure_reports",
        OFFLINE_AREA, 44,
        "Accumulate matching receipt-verified failures across independently revoked bindings.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_failure_report", "report_a"],
         ["agent", "has_procedure_failure_report", "report_b"],
         ["report_a", "reports_failed_procedure", "target"]],
        And(policy_on(),
            Eq(A("report_a", "status"), L("verified_effect_mismatch_residual")),
            Eq(A("report_b", "status"), L("verified_effect_mismatch_residual")),
            Eq(A("report_a", "procedure_id"), A("report_b", "procedure_id")),
            Eq(A("report_a", "procedure_id"), A("target", "procedure_id")),
            Not(Eq(A("report_a", "binding_id"), A("report_b", "binding_id"))),
            Eq(A("report_a", "residual_step_index"), A("report_b", "residual_step_index")),
            Eq(A("report_a", "expected_state_key"), A("report_b", "expected_state_key")),
            Eq(A("report_a", "last_verified_state_key"),
               A("report_b", "last_verified_state_key")),
            Not(Eq(A("report_a", "last_verified_state_key"),
                   A("report_a", "expected_state_key"))),
            Not(Eq(A("report_a", "task_context_id"), A("report_b", "task_context_id"))),
            Not(Eq(A("report_a", "failure_receipt_id"), A("report_b", "failure_receipt_id"))),
            Lt(V("report_a"), V("report_b")), Not(existing)),
        [["add_node_if_absent", "proposal", "ProcedureRevisionProposal", {
            "proposal_id": T(proposal_id),
            "status": "unassessed_counterexample_candidate",
            "revision_kind": "expand_guarded_recovery_branch",
            "parent_procedure_id": T(A("report_a", "procedure_id")),
            "parent_binding_id": T(A("report_a", "binding_id")),
            "failure_report_pair": T(Vec(A("report_a", "report_id"),
                                          A("report_b", "report_id"))),
            "failure_binding_pair": T(Vec(A("report_a", "binding_id"),
                                           A("report_b", "binding_id"))),
            "step_index": T(A("report_a", "residual_step_index")),
            "expected_state_key": T(A("report_a", "expected_state_key")),
            "counterexample_state_key": T(A("report_a", "last_verified_state_key")),
            "task_context_pair": T(Vec(A("report_a", "task_context_id"),
                                        A("report_b", "task_context_id"))),
            "failure_receipt_pair": T(Vec(A("report_a", "failure_receipt_id"),
                                           A("report_b", "failure_receipt_id"))),
            "proposed_branch_target": "planner_recovery_required",
            "promotion_status": "requires_held_out_success_evidence",
            "executable": False,
            "provenance": "cross_binding_distinct_context_receipt_counterexamples"}],
         ["add_edge", "agent", "has_procedure_revision_proposal", "proposal", {}],
         ["add_edge", "proposal", "revises_target_procedure", "target", {}],
         ["add_edge", "proposal", "motivated_by_failure_report", "report_a", {}],
         ["add_edge", "proposal", "motivated_by_failure_report", "report_b", {}]],
        batch=False)


def attach_planner_candidate_to_expansion_proposal_rule():
    earlier_equivalent_candidate = Exists(
        N("request", "has_imagined_plan_candidate"), "earlier_candidate",
        And(Not(Eq(V("earlier_candidate"), V("candidate"))),
            Eq(A("earlier_candidate", "path_identity"), A("candidate", "path_identity")),
            Lt(V("earlier_candidate"), V("candidate"))))
    earlier_matching_plan = Exists(
        N("agent", "has_cognition_plan_request"), "earlier_request",
        And(Not(Eq(V("earlier_request"), V("request"))),
            Eq(A("earlier_request", "status"), L("solved")),
            Lt(A("earlier_request", "request_id"), A("request", "request_id")),
            Eq(Count(N("earlier_request", "has_imagined_plan_candidate")), L(1)),
            Exists(N("earlier_request", "has_start_state"), "earlier_start",
                   Eq(A("earlier_start", "state_key"),
                      A("proposal", "counterexample_state_key"))),
            Exists(N("earlier_request", "has_goal_state"), "earlier_goal",
                   Eq(A("earlier_goal", "state_key"),
                      A("proposal", "expected_state_key")))))
    return rule(
        "pl_attach_matching_recovery_plan_to_expansion_proposal", OFFLINE_AREA, 44,
        "Attach a solved, exact counterexample-to-resume planner candidate to an unassessed guarded expansion proposal.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["agent", "has_cognition_plan_request", "request"],
         ["request", "has_start_state", "start"],
         ["request", "has_goal_state", "goal"],
         ["request", "has_imagined_plan_candidate", "candidate"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("proposal", "status"), L("unassessed_counterexample_candidate")),
            Eq(A("request", "status"), L("solved")),
            Eq(A("start", "state_key"), A("proposal", "counterexample_state_key")),
            Eq(A("goal", "state_key"), A("proposal", "expected_state_key")),
            not_none(A("candidate", "first_action_key")),
            Eq(Count(MapSet(N("request", "has_imagined_plan_candidate"),
                            "candidate_identity", A("candidate_identity", "path_identity"))),
               L(1)),
            Not(earlier_equivalent_candidate),
            Eq(Count(N("proposal", "has_recovery_plan_candidate")), L(0)),
            Not(earlier_matching_plan)),
        [["add_edge", "proposal", "has_recovery_plan_request", "request", {}],
         ["add_edge", "proposal", "has_recovery_plan_candidate", "candidate", {}],
         ["set_attr", "proposal", "recovery_plan_request_id", T(A("request", "request_id"))],
         ["set_attr", "proposal", "recovery_plan_candidate_id",
          T(A("candidate", "path_identity"))],
         ["set_attr", "proposal", "planned_recovery_action_key",
          T(A("candidate", "first_action_key"))],
         ["set_attr", "proposal", "recovery_plan_status", "solved"]],
        batch=False)


def propose_procedure_simplification_from_receipt_verified_ablations_rule():
    def trace_receipt_set(evidence_var):
        return MapSet(A(evidence_var, "receipt_ids"), "listed_receipt", V("listed_receipt"))

    def action_receipt_set(evidence_var, action_var):
        return MapSet(N(evidence_var, "has_ablation_action"), action_var,
                      A(action_var, "sink_receipt_id"))

    def unverified_actions(evidence_var, suffix):
        action_var = f"trace_action_{suffix}"
        auth_var = f"trace_auth_{suffix}"
        obs_var = f"trace_obs_{suffix}"
        valid_auth = Exists(
            N(action_var, "has_action_authorization"), auth_var,
            And(Eq(A(auth_var, "status"), L("consumed")),
                Eq(A(auth_var, "request_id"), A(action_var, "request_id")),
                Eq(A(auth_var, "action_key"), A(action_var, "action_key")),
                Eq(A(auth_var, "sink_route"), A(action_var, "sink_route")),
                Eq(A(auth_var, "source_epoch"), A(action_var, "source_epoch"))))
        valid_observation = Exists(
            N(action_var, "has_procedure_action_observation"), obs_var,
            And(Eq(A(obs_var, "status"), L("verified")),
                Eq(A(obs_var, "action_request_id"), A(action_var, "request_id")),
                Eq(A(obs_var, "source_epoch"), A(action_var, "source_epoch")),
                Eq(A(obs_var, "sink_receipt_id"), A(action_var, "sink_receipt_id")),
                Eq(A(obs_var, "observed_state_key"), A(action_var, "expected_state_key"))))
        return FilterList(
            N(evidence_var, "has_ablation_action"), action_var,
            Not(And(Eq(A(action_var, "status"), L("emitted")),
                    not_none(A(action_var, "sink_receipt_id")),
                    valid_auth, valid_observation)))

    new_index = V("new_index")
    filtered_program = FilterList(
        A("target", "program_term"), "old_step",
        Not(Eq(IndexAt(V("old_step"), L(1)), A("evidence_a", "omitted_step_index"))))
    retained_program_fields = [IndexAt(V("retained_step"), L(index))
                               for index in range(2, 11)]
    retained_program_fields[1] = {
        "type": "IfThenElse", "cond": Eq(new_index, L(0)),
        "then": A("target", "entry_state_key"),
        "other": retained_program_fields[1],
    }
    program_without_step = {
        "type": "IndexedMap", "source": filtered_program,
        "item_name": "retained_step", "index_name": "new_index",
        "value": Vec(L("step"), new_index, *retained_program_fields),
    }
    filtered_roles = FilterList(
        A("target", "role_program_term"), "old_role_step",
        Not(Eq(IndexAt(V("old_role_step"), L(1)), A("evidence_a", "omitted_step_index"))))
    prior_role = IndexAt(filtered_roles, {"type": "Minus", "a": new_index, "b": L(1)})
    current_input = IndexAt(IndexAt(V("retained_role"), L(3)), L(1))
    current_input_role = IndexAt(V("retained_role"), L(3))
    rebased_input = {"type": "IfThenElse", "cond": Eq(new_index, L(0)),
                     "then": Vec(L("input_state"), A("target", "entry_state_key")),
                     "other": current_input_role}
    previous_effect = IndexAt(IndexAt(prior_role, L(4)), L(1))
    role_without_step = {
        "type": "IndexedMap", "source": filtered_roles,
        "item_name": "retained_role", "index_name": "new_index",
        "value": Vec(L("step"), new_index,
                      IndexAt(V("retained_role"), L(2)),
                      rebased_input,
                      IndexAt(V("retained_role"), L(4)),
                      IndexAt(V("retained_role"), L(5)),
                      Vec(L("input_from_previous_receipt"), Gt(new_index, L(0))),
                      Vec(L("previous_effect_matches_input"),
                          Or(Eq(new_index, L(0)), Eq(previous_effect, current_input))),
                      IndexAt(V("retained_role"), L(8))),
    }
    feedback_failures = FilterList(
        role_without_step, "revised_role_step",
        Not(Eq(IndexAt(IndexAt(V("revised_role_step"), L(7)), L(1)), L(True))))
    proposal_id = StringConcat(L("procedure-simplification:"), A("target", "procedure_id"),
                                L(":"), A("evidence_a", "omitted_step_index"))
    existing = Exists(N("agent", "has_procedure_revision_proposal"), "old_proposal",
                      Eq(A("old_proposal", "proposal_id"), proposal_id))
    superseded_a = Exists(
        N("agent", "has_procedure_ablation_evidence"), "earlier_a",
        And(Eq(A("earlier_a", "task_context_id"), A("evidence_a", "task_context_id")),
            Lt(A("earlier_a", "evidence_id"), A("evidence_a", "evidence_id"))))
    superseded_b = Exists(
        N("agent", "has_procedure_ablation_evidence"), "earlier_b",
        And(Eq(A("earlier_b", "task_context_id"), A("evidence_b", "task_context_id")),
            Lt(A("earlier_b", "evidence_id"), A("evidence_b", "evidence_id"))))
    return rule(
        "pl_propose_step_removal_after_independent_verified_ablations", OFFLINE_AREA, 45,
        "Propose removing one procedure step only after two distinct-context, receipt-verified ablations preserve entry, goal, feedback continuity and required constraints; rebind the first retained operation to the entry state.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "target"],
         ["agent", "has_procedure_ablation_evidence", "evidence_a"],
         ["agent", "has_procedure_ablation_evidence", "evidence_b"],
         ["evidence_a", "has_terminal_action_request", "terminal_a"],
         ["evidence_b", "has_terminal_action_request", "terminal_b"],
         ["evidence_a", "has_ablation_action", "trace_action_a"],
         ["evidence_b", "has_ablation_action", "trace_action_b"],
         ["terminal_a", "has_action_authorization", "authorization_a"],
         ["terminal_b", "has_action_authorization", "authorization_b"],
         ["terminal_a", "has_procedure_action_observation", "observation_a"],
         ["terminal_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(),
            Eq(A("target", "status"), L("candidate")),
            Eq(A("target", "evidence_status"), L("whole_path_receipt_verified")),
            Eq(A("target", "feedback_chain_status"), L("verified")),
            Eq(A("evidence_a", "status"), L("receipt_verified_success")),
            Eq(A("evidence_b", "status"), L("receipt_verified_success")),
            Eq(A("evidence_a", "procedure_id"), A("target", "procedure_id")),
            Eq(A("evidence_b", "procedure_id"), A("target", "procedure_id")),
            Eq(A("evidence_a", "target_model_id"), A("target", "source_model_id")),
            Eq(A("evidence_b", "target_model_id"), A("target", "source_model_id")),
            Eq(A("evidence_a", "omitted_step_index"), A("evidence_b", "omitted_step_index")),
            Gte(A("evidence_a", "omitted_step_index"), L(0)),
            Lt(A("evidence_a", "omitted_step_index"), Count(A("target", "program_term"))),
            Gt(Count(A("target", "program_term")), L(1)),
            Eq(A("evidence_a", "goal_status"), L("succeeded")),
            Eq(A("evidence_b", "goal_status"), L("succeeded")),
            Eq(A("evidence_a", "goal_state_key"), A("target", "goal_state_key")),
            Eq(A("evidence_b", "goal_state_key"), A("target", "goal_state_key")),
            Eq(A("evidence_a", "entry_state_key"), A("target", "entry_state_key")),
            Eq(A("evidence_b", "entry_state_key"), A("target", "entry_state_key")),
            Eq(A("evidence_a", "constraints_preserved"), L(True)),
            Eq(A("evidence_b", "constraints_preserved"), L(True)),
            Eq(A("terminal_a", "status"), L("emitted")),
            Eq(A("terminal_b", "status"), L("emitted")),
            Eq(A("terminal_a", "sink_receipt_id"), A("evidence_a", "receipt_id")),
            Eq(A("terminal_b", "sink_receipt_id"), A("evidence_b", "receipt_id")),
            Eq(A("authorization_a", "status"), L("consumed")),
            Eq(A("authorization_b", "status"), L("consumed")),
            Eq(A("authorization_a", "request_id"), A("terminal_a", "request_id")),
            Eq(A("authorization_b", "request_id"), A("terminal_b", "request_id")),
            Eq(A("authorization_a", "action_key"), A("terminal_a", "action_key")),
            Eq(A("authorization_b", "action_key"), A("terminal_b", "action_key")),
            Eq(A("authorization_a", "sink_route"), A("terminal_a", "sink_route")),
            Eq(A("authorization_b", "sink_route"), A("terminal_b", "sink_route")),
            Eq(A("authorization_a", "source_epoch"), A("terminal_a", "source_epoch")),
            Eq(A("authorization_b", "source_epoch"), A("terminal_b", "source_epoch")),
            Eq(A("observation_a", "status"), L("verified")),
            Eq(A("observation_b", "status"), L("verified")),
            Eq(A("observation_a", "action_request_id"), A("terminal_a", "request_id")),
            Eq(A("observation_b", "action_request_id"), A("terminal_b", "request_id")),
            Eq(A("observation_a", "source_epoch"), A("terminal_a", "source_epoch")),
            Eq(A("observation_b", "source_epoch"), A("terminal_b", "source_epoch")),
            Eq(A("observation_a", "sink_receipt_id"), A("terminal_a", "sink_receipt_id")),
            Eq(A("observation_b", "sink_receipt_id"), A("terminal_b", "sink_receipt_id")),
            Eq(A("observation_a", "observed_state_key"), A("evidence_a", "goal_state_key")),
            Eq(A("observation_b", "observed_state_key"), A("evidence_b", "goal_state_key")),
            Eq(A("terminal_a", "request_id"), A("evidence_a", "terminal_action_request_id")),
            Eq(A("terminal_b", "request_id"), A("evidence_b", "terminal_action_request_id")),
            Not(Eq(A("evidence_a", "task_context_id"),
                   A("evidence_b", "task_context_id"))),
            Not(Eq(A("evidence_a", "receipt_id"), A("evidence_b", "receipt_id"))),
            Gt(Count(A("evidence_a", "receipt_ids")), L(0)),
            Gt(Count(A("evidence_b", "receipt_ids")), L(0)),
            {"type": "In", "member": A("evidence_a", "receipt_id"),
             "container": A("evidence_a", "receipt_ids")},
            {"type": "In", "member": A("evidence_b", "receipt_id"),
             "container": A("evidence_b", "receipt_ids")},
            Eq(Count(N("evidence_a", "has_ablation_action")),
               Count(A("evidence_a", "receipt_ids"))),
            Eq(Count(N("evidence_b", "has_ablation_action")),
               Count(A("evidence_b", "receipt_ids"))),
            Eq(Count(action_receipt_set("evidence_a", "receipt_action_a")),
               Count(A("evidence_a", "receipt_ids"))),
            Eq(Count(action_receipt_set("evidence_b", "receipt_action_b")),
               Count(A("evidence_b", "receipt_ids"))),
            Eq(trace_receipt_set("evidence_a"),
               action_receipt_set("evidence_a", "receipt_action_a")),
            Eq(trace_receipt_set("evidence_b"),
               action_receipt_set("evidence_b", "receipt_action_b")),
            Eq(Count(unverified_actions("evidence_a", "a")), L(0)),
            Eq(Count(unverified_actions("evidence_b", "b")), L(0)),
            Not(superseded_a), Not(superseded_b),
            Eq(Count(feedback_failures), L(0)),
            Lt(A("evidence_a", "evidence_id"), A("evidence_b", "evidence_id")),
            Not(existing)),
        [["add_node_if_absent", "proposal", "ProcedureRevisionProposal", {
            "proposal_id": T(proposal_id),
            "status": "unassessed_ablation_candidate",
            "revision_kind": "simplify_remove_step",
            "parent_procedure_id": T(A("target", "procedure_id")),
            "parent_version_id": T(A("target", "version_id")),
            "omitted_step_index": T(A("evidence_a", "omitted_step_index")),
            "proposed_program_term": T(program_without_step),
            "proposed_role_program_term": T(role_without_step),
            "step_count": T(Count(filtered_program)),
            "task_context_pair": T(Vec(A("evidence_a", "task_context_id"),
                                        A("evidence_b", "task_context_id"))),
            "ablation_receipt_pair": T(Vec(A("evidence_a", "receipt_id"),
                                            A("evidence_b", "receipt_id"))),
            "promotion_status": "requires_fresh_held_out_revision_evaluation",
            "executable": False,
            "provenance": "two_successful_receipt_verified_step_ablations"}],
         ["add_edge", "agent", "has_procedure_revision_proposal", "proposal", {}],
         ["add_edge", "proposal", "revises_target_procedure", "target", {}]],
        batch=False)


def promote_simplification_after_held_out_receipt_evaluation_rule():
    version_id = StringConcat(A("proposal", "proposal_id"), L(":held-out:v1"))
    existing = Exists(N("agent", "has_procedure_definition"), "old_version",
                      Eq(A("old_version", "version_id"), version_id))
    inherited_branch_index = A("parent", "recovery_branch_step_index")
    rebased_branch_index = IfThenElse(
        Eq(A("parent", "revision_kind"), L("expand_guarded_recovery_branch")),
        IfThenElse(Gt(inherited_branch_index, A("proposal", "omitted_step_index")),
                   {"type": "Minus", "a": inherited_branch_index, "b": L(1)},
                   inherited_branch_index),
        L(None))
    evaluated_program = A("proposal", "proposed_program_term")
    return rule(
        "pl_create_simplified_version_after_held_out_receipts",
        OFFLINE_AREA, 46,
        "Create an immutable simplified candidate version only after held-out receipt-verified evaluation preserves coverage and constraints with no regressions.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "revises_target_procedure", "parent"],
         ["proposal", "has_revision_evaluation", "evaluation"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
            Eq(A("proposal", "status"), L("unassessed_ablation_candidate")),
            Or(Not(Eq(A("parent", "revision_kind"),
                      L("expand_guarded_recovery_branch"))),
               Not(Eq(A("parent", "recovery_branch_step_index"),
                      A("proposal", "omitted_step_index")))),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            Or(Eq(A("evaluation", "transfer_partition_role"), L("source_witness")),
               Eq(A("evaluation", "transfer_partition_role"), L("target_held_out"))),
            Gt(A("evaluation", "held_out_case_count"), L(1)),
            Eq(A("evaluation", "receipt_verified_history_count"),
               A("evaluation", "held_out_case_count")),
            Not(Eq(IndexAt(A("evaluation", "target_context_pair"), L(0)),
                   IndexAt(A("evaluation", "target_context_pair"), L(1)))),
            Eq(A("evaluation", "all_receipts_verified"), L(True)),
            Eq(A("evaluation", "coverage_preserved"), L(True)),
            Eq(A("evaluation", "constraints_preserved"), L(True)),
            Eq(A("evaluation", "regression_count"), L(0)),
            Eq(A("evaluation", "false_activation_count"), L(0)),
            _relational_information_gate("pol", "evaluation"),
            _complete_heldout_linear_trace(evaluated_program),
            Not(existing)),
        [["add_node_if_absent", "version", "ProcedureDefinition", {
            "procedure_id": T(version_id), "version_id": T(version_id),
            "status": "candidate", "revision_kind": "simplify_remove_step",
            "parent_procedure_id": T(A("parent", "procedure_id")),
            "revision_proposal_id": T(A("proposal", "proposal_id")),
            "source_model_id": T(A("parent", "source_model_id")),
            "source_task_id": T(A("parent", "source_task_id")),
            "source_epoch": T(A("parent", "source_epoch")),
            "entry_state_key": T(A("parent", "entry_state_key")),
            "goal_state_key": T(A("parent", "goal_state_key")),
            "program_term": T(A("proposal", "proposed_program_term")),
            "role_program_term": T(A("proposal", "proposed_role_program_term")),
            "step_count": T(A("proposal", "step_count")),
            "recovery_branch_step_index": T(rebased_branch_index),
            "recovery_branch_guard_state": T(A("parent", "recovery_branch_guard_state")),
            "recovery_branch_resume_state": T(A("parent", "recovery_branch_resume_state")),
            "recovery_branch_program_term": T(A("parent", "recovery_branch_program_term")),
            "evidence_status": "revision_held_out_receipts_verified",
            "feedback_chain_status": "verified",
            "generalization_status": "unassessed",
            "executable": False,
            "revision_evaluation_id": T(A("evaluation", "evaluation_id")),
            "transfer_partition_role": T(A("evaluation", "transfer_partition_role")),
            "provenance": "held_out_receipt_verified_simplification"}],
         ["add_edge", "agent", "has_procedure_definition", "version", {}],
         ["add_edge", "proposal", "produced_revision", "version", {}],
         ["add_edge", "version", "revises_procedure", "parent", {}],
         ["add_edge", "version", "has_revision_evaluation", "evaluation", {}],
         ["set_attr", "proposal", "status", "held_out_candidate_version_created"]],
        batch=False)


def materialize_simplification_candidate_rule():
    version_id = StringConcat(A("proposal", "proposal_id"), L(":planned-candidate:v1"))
    existing = Exists(N("agent", "has_procedure_definition"), "old_version",
                      Eq(A("old_version", "version_id"), version_id))
    inherited_branch_index = A("parent", "recovery_branch_step_index")
    rebased_branch_index = IfThenElse(
        Eq(A("parent", "revision_kind"), L("expand_guarded_recovery_branch")),
        IfThenElse(Gt(inherited_branch_index, A("proposal", "omitted_step_index")),
                   {"type": "Minus", "a": inherited_branch_index, "b": L(1)},
                   inherited_branch_index),
        L(None))
    return rule(
        "pl_materialize_receipt_verified_simplification_candidate", OFFLINE_AREA, 45,
        "Create an inert immutable simplified candidate from a receipt-backed proposal while preserving and rebasing any inherited recovery branch.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "revises_target_procedure", "parent"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
            Eq(A("proposal", "status"), L("unassessed_ablation_candidate")),
            not_none(A("proposal", "proposed_program_term")),
            not_none(A("proposal", "proposed_role_program_term")),
            Gt(A("proposal", "step_count"), L(0)),
            Or(Not(Eq(A("parent", "revision_kind"),
                      L("expand_guarded_recovery_branch"))),
               Not(Eq(A("parent", "recovery_branch_step_index"),
                      A("proposal", "omitted_step_index")))),
            Not(existing)),
        [["add_node_if_absent", "version", "ProcedureDefinition", {
            "procedure_id": T(version_id), "version_id": T(version_id),
            "status": "candidate", "revision_kind": "simplify_remove_step",
            "parent_procedure_id": T(A("parent", "procedure_id")),
            "source_model_id": T(A("parent", "source_model_id")),
            "source_task_id": T(A("parent", "source_task_id")),
            "source_epoch": T(A("parent", "source_epoch")),
            "entry_state_key": T(A("parent", "entry_state_key")),
            "goal_state_key": T(A("parent", "goal_state_key")),
            "program_term": T(A("proposal", "proposed_program_term")),
            "role_program_term": T(A("proposal", "proposed_role_program_term")),
            "step_count": T(A("proposal", "step_count")),
            "recovery_branch_step_index": T(rebased_branch_index),
            "recovery_branch_guard_state": T(A("parent", "recovery_branch_guard_state")),
            "recovery_branch_resume_state": T(A("parent", "recovery_branch_resume_state")),
            "recovery_branch_program_term": T(A("parent", "recovery_branch_program_term")),
            "evidence_status": "receipt_verified_ablation_candidate",
            "feedback_chain_status": "verified", "generalization_status": "unassessed",
            "executable": False,
            "revision_proposal_id": T(A("proposal", "proposal_id")),
            "provenance": "two_context_receipt_verified_simplification_candidate"}],
         ["add_edge", "agent", "has_procedure_definition", "version", {}],
         ["add_edge", "proposal", "produced_revision", "version", {}],
         ["add_edge", "version", "revises_procedure", "parent", {}]],
        batch=False)


def materialize_expanded_simplified_candidate_rule():
    version_id = StringConcat(
        A("expansion", "version_id"), L(":simplified:"),
        A("proposal", "proposal_id"), L(":candidate:v1"))
    existing = Exists(N("agent", "has_procedure_definition"), "old_version",
                      Eq(A("old_version", "version_id"), version_id))
    inherited_branch_index = A("expansion", "recovery_branch_step_index")
    rebased_branch_index = IfThenElse(
        Gt(inherited_branch_index, A("proposal", "omitted_step_index")),
        {"type": "Minus", "a": inherited_branch_index, "b": L(1)},
        inherited_branch_index)
    return rule(
        "pl_materialize_expanded_then_simplified_candidate", OFFLINE_AREA, 45,
        "Compose a receipt-proposed simplification with a planned expansion while retaining and rebasing the expansion's guarded recovery branch.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "revises_target_procedure", "base"],
         ["proposal", "produced_revision", "simplified_candidate"],
         ["agent", "has_procedure_definition", "expansion"],
         ["expansion", "revises_procedure", "base"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
            Eq(A("proposal", "status"), L("unassessed_ablation_candidate")),
            Eq(A("simplified_candidate", "revision_kind"), L("simplify_remove_step")),
            Eq(A("simplified_candidate", "evidence_status"),
               L("receipt_verified_ablation_candidate")),
            Eq(A("simplified_candidate", "parent_procedure_id"),
               A("base", "procedure_id")),
            Eq(A("expansion", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("expansion", "executable"), L(False)),
            Eq(A("expansion", "provenance"),
               L("unique_solved_planner_route_candidate")),
            Eq(A("expansion", "parent_procedure_id"), A("base", "procedure_id")),
            not_none(A("expansion", "recovery_branch_program_term")),
            Not(Eq(A("expansion", "recovery_branch_step_index"),
                   A("proposal", "omitted_step_index"))),
            Gt(A("proposal", "step_count"), L(0)),
            Not(existing)),
        [["add_node_if_absent", "version", "ProcedureDefinition", {
            "procedure_id": T(version_id), "version_id": T(version_id),
            "status": "candidate", "revision_kind": "simplify_remove_step",
            "parent_procedure_id": T(A("expansion", "procedure_id")),
            "source_model_id": T(A("expansion", "source_model_id")),
            "source_task_id": T(A("expansion", "source_task_id")),
            "source_epoch": T(A("expansion", "source_epoch")),
            "entry_state_key": T(A("expansion", "entry_state_key")),
            "goal_state_key": T(A("expansion", "goal_state_key")),
            "program_term": T(A("proposal", "proposed_program_term")),
            "role_program_term": T(A("proposal", "proposed_role_program_term")),
            "step_count": T(A("proposal", "step_count")),
            "recovery_branch_step_index": T(rebased_branch_index),
            "recovery_branch_guard_state": T(A("expansion", "recovery_branch_guard_state")),
            "recovery_branch_resume_state": T(A("expansion", "recovery_branch_resume_state")),
            "recovery_branch_program_term": T(A("expansion", "recovery_branch_program_term")),
            "evidence_status": "composed_expansion_simplification_candidate",
            "feedback_chain_status": "verified", "generalization_status": "unassessed",
            "executable": False,
            "revision_proposal_id": T(A("proposal", "proposal_id")),
            "expansion_version_id": T(A("expansion", "version_id")),
            "provenance": "planned_expansion_composed_with_receipt_verified_simplification"}],
         ["add_edge", "agent", "has_procedure_definition", "version", {}],
         ["add_edge", "proposal", "produced_revision", "version", {}],
         ["add_edge", "version", "revises_procedure", "expansion", {}],
         ["add_edge", "version", "composes_recovery_from", "expansion", {}]],
        batch=False)


def ground_rebased_simplified_first_step_rule():
    """Ground the rebased first instruction from two held-out native traces."""
    step_id = StringConcat(A("version", "version_id"), L(":step:0"))
    instruction = IndexAt(A("version", "program_term"), L(0))
    existing = Exists(N("version", "has_procedure_step"), "old_step",
                      Eq(A("old_step", "step_id"), step_id))
    return rule(
        "pl_ground_rebased_first_step_from_heldout_receipts", OFFLINE_AREA, 51,
        "Ground a simplified revision's rebased first instruction only from matching action, consumed authorization and verified observation evidence in two distinct held-out contexts.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "produced_revision", "version"],
         ["proposal", "has_revision_evaluation", "evaluation"],
         ["evaluation", "has_revision_step_evidence", "evidence_a"],
         ["evaluation", "has_revision_step_evidence", "evidence_b"],
         ["evidence_a", "has_step_action_request", "action_a"],
         ["evidence_b", "has_step_action_request", "action_b"],
         ["action_a", "has_action_authorization", "auth_a"],
         ["action_b", "has_action_authorization", "auth_b"],
         ["action_a", "has_procedure_action_observation", "observation_a"],
         ["action_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
            Eq(A("version", "revision_kind"), L("simplify_remove_step")),
            Eq(A("version", "evidence_status"), L("revision_held_out_receipts_verified")),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            Eq(A("evaluation", "evidence_origin"), L("native_g3_held_out_execution")),
            Eq(A("evidence_a", "procedure_version_id"), A("version", "version_id")),
            Eq(A("evidence_b", "procedure_version_id"), A("version", "version_id")),
            Eq(A("evidence_a", "revision_step_index"), L(0)),
            Eq(A("evidence_b", "revision_step_index"), L(0)),
            Eq(A("evidence_a", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence_b", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence_a", "task_context_id"),
               IndexAt(A("evaluation", "target_context_pair"), L(0))),
            Eq(A("evidence_b", "task_context_id"),
               IndexAt(A("evaluation", "target_context_pair"), L(1))),
            Eq(A("evidence_a", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("evidence_b", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("action_a", "status"), L("emitted")),
            Eq(A("action_b", "status"), L("emitted")),
            Eq(A("action_a", "action_key"), _step_field(instruction, 2)),
            Eq(A("action_b", "action_key"), _step_field(instruction, 2)),
            Eq(A("action_a", "precondition_state_key"), A("evidence_a", "precondition_state_key")),
            Eq(A("action_b", "precondition_state_key"), A("evidence_b", "precondition_state_key")),
            Eq(A("action_a", "expected_state_key"), _step_field(instruction, 4)),
            Eq(A("action_b", "expected_state_key"), _step_field(instruction, 4)),
            not_none(A("action_a", "request_id")), not_none(A("action_b", "request_id")),
            not_none(A("action_a", "sink_receipt_id")), not_none(A("action_b", "sink_receipt_id")),
            Not(Eq(A("action_a", "request_id"), A("action_b", "request_id"))),
            Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
            Eq(A("auth_a", "status"), L("consumed")),
            Eq(A("auth_b", "status"), L("consumed")),
            Eq(A("auth_a", "request_id"), A("action_a", "request_id")),
            Eq(A("auth_b", "request_id"), A("action_b", "request_id")),
            Eq(A("auth_a", "action_key"), A("action_a", "action_key")),
            Eq(A("auth_b", "action_key"), A("action_b", "action_key")),
            Eq(A("auth_a", "sink_route"), A("action_a", "sink_route")),
            Eq(A("auth_b", "sink_route"), A("action_b", "sink_route")),
            Eq(A("auth_a", "source_epoch"), A("action_a", "source_epoch")),
            Eq(A("auth_b", "source_epoch"), A("action_b", "source_epoch")),
            Eq(A("observation_a", "status"), L("verified")),
            Eq(A("observation_b", "status"), L("verified")),
            Eq(A("observation_a", "action_request_id"), A("action_a", "request_id")),
            Eq(A("observation_b", "action_request_id"), A("action_b", "request_id")),
            Eq(A("observation_a", "sink_receipt_id"), A("action_a", "sink_receipt_id")),
            Eq(A("observation_b", "sink_receipt_id"), A("action_b", "sink_receipt_id")),
            Eq(A("observation_a", "source_epoch"), A("action_a", "source_epoch")),
            Eq(A("observation_b", "source_epoch"), A("action_b", "source_epoch")),
            Eq(A("observation_a", "observed_state_key"), _step_field(instruction, 4)),
            Eq(A("observation_b", "observed_state_key"), _step_field(instruction, 4)),
            Not(existing)),
        [["add_node_if_absent", "step", "ProcedureStep", {
            "step_id": T(step_id), "step_index": 1,
            "binding_status": "source_local_verified",
            "operation_key": T(_step_field(instruction, 2)),
            "precondition_state_key": T(_step_field(instruction, 3)),
            "expected_state_key": T(_step_field(instruction, 4)),
            "effect_duration": T(_step_field(instruction, 5)),
            "effect_values": T(_step_field(instruction, 6)),
            "required_effort": T(_step_field(instruction, 7)),
            "effect_times": T(_step_field(instruction, 8)),
            "effect_widths": T(_step_field(instruction, 9)),
            "intervention_unit": T(_step_field(instruction, 10)),
            "source_request_id": T(A("action_a", "request_id")),
            "source_receipt_id": T(A("action_a", "sink_receipt_id")),
            "source_epoch": T(A("action_a", "source_epoch")),
            "evidence_contexts": T(Vec(A("evidence_a", "task_context_id"),
                                        A("evidence_b", "task_context_id"))),
            "provenance": "rebased_step_two_context_native_receipts"}],
         ["add_edge", "version", "has_procedure_step", "step", {}],
         ["add_edge", "step", "derived_from_action_request", "action_a", {}],
         ["add_edge", "step", "has_revision_step_evidence", "evidence_a", {}],
         ["add_edge", "step", "has_revision_step_evidence", "evidence_b", {}]],
        batch=False)


def materialize_planned_expansion_candidate_rule():
    version_id = StringConcat(A("proposal", "proposal_id"), L(":planned-candidate:v1"))
    existing = Exists(N("agent", "has_procedure_definition"), "old_version",
                      Eq(A("old_version", "version_id"), version_id))
    branch_program = A("arrival", "path_program")
    first_step = IndexAt(branch_program, L(0))
    last_step = IndexAt(branch_program, {"type": "Minus",
                                         "a": Count(branch_program), "b": L(1)})
    return rule(
        "pl_materialize_planned_expansion_candidate", OFFLINE_AREA, 45,
        "Create an inert immutable expansion candidate from a uniquely solved multi-step planner route whose complete path connects the proposal's counterexample to its resume state.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "revises_target_procedure", "parent"],
         ["proposal", "has_recovery_plan_request", "request"],
         ["proposal", "has_recovery_plan_candidate", "candidate"],
         ["request", "has_start_state", "start"],
         ["request", "has_goal_state", "goal"],
         ["candidate", "has_terminal_path_arrival", "arrival"],
         ["arrival", "via_transition", "transition"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("proposal", "recovery_plan_status"), L("solved")),
            Eq(A("proposal", "status"), L("unassessed_counterexample_candidate")),
            Eq(A("request", "status"), L("solved")),
            Eq(A("start", "state_key"), A("proposal", "counterexample_state_key")),
            Eq(A("goal", "state_key"), A("proposal", "expected_state_key")),
            Gt(Count(branch_program), L(0)),
            Eq(_step_field(first_step, 2), A("candidate", "first_action_key")),
            Eq(_step_field(first_step, 3), A("proposal", "counterexample_state_key")),
            Eq(_step_field(last_step, 4), A("proposal", "expected_state_key")),
            Eq(A("transition", "model_id"), A("request", "model_id")),
            Eq(A("transition", "model_epoch"), A("request", "model_epoch")),
            Eq(A("proposal", "planned_recovery_action_key"),
               _step_field(first_step, 2)),
            Not(existing)),
        [["add_node_if_absent", "version", "ProcedureDefinition", {
            "procedure_id": T(version_id), "version_id": T(version_id),
            "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
            "parent_procedure_id": T(A("parent", "procedure_id")),
            "revision_proposal_id": T(A("proposal", "proposal_id")),
            "source_model_id": T(A("parent", "source_model_id")),
            "source_task_id": T(A("parent", "source_task_id")),
            "source_epoch": T(A("parent", "source_epoch")),
            "entry_state_key": T(A("parent", "entry_state_key")),
            "goal_state_key": T(A("parent", "goal_state_key")),
            "program_term": T(A("parent", "program_term")),
            "role_program_term": T(A("parent", "role_program_term")),
            "step_count": T(A("parent", "step_count")),
            "recovery_branch_step_index": T(A("proposal", "step_index")),
            "recovery_branch_guard_state": T(A("proposal", "counterexample_state_key")),
            "recovery_branch_resume_state": T(A("proposal", "expected_state_key")),
            "recovery_branch_program_term": T(branch_program),
            "evidence_status": "planner_derived_candidate_unverified",
            "feedback_chain_status": "verified", "generalization_status": "unassessed",
            "executable": False,
            "revision_proposal_id": T(A("proposal", "proposal_id")),
            "provenance": "unique_solved_planner_route_candidate"}],
         ["add_edge", "agent", "has_procedure_definition", "version", {}],
         ["add_edge", "proposal", "produced_revision", "version", {}],
         ["add_edge", "version", "revises_procedure", "parent", {}]],
        batch=False)


def _complete_heldout_linear_trace(evaluated_program):
    """Require receipt-linked evidence for every revised main-path step/context."""
    step_indices = IndexedMap(
        evaluated_program, "planned_program_step", "revision_step_index",
        V("revision_step_index"))
    step = IndexAt(evaluated_program, V("revision_step_index"))
    valid_authorization = Exists(
        N("trace_action", "has_action_authorization"), "trace_auth",
        And(Eq(A("trace_auth", "status"), L("consumed")),
            Eq(A("trace_auth", "request_id"), A("trace_action", "request_id")),
            Eq(A("trace_auth", "action_key"), A("trace_action", "action_key")),
            Eq(A("trace_auth", "sink_route"), A("trace_action", "sink_route")),
            Eq(A("trace_auth", "source_epoch"), A("trace_action", "source_epoch"))))
    valid_observation = Exists(
        N("trace_action", "has_procedure_action_observation"), "trace_observation",
        And(Eq(A("trace_observation", "status"), L("verified")),
            Eq(A("trace_observation", "action_request_id"),
               A("trace_action", "request_id")),
            Eq(A("trace_observation", "sink_receipt_id"),
               A("trace_action", "sink_receipt_id")),
            Eq(A("trace_observation", "source_epoch"),
               A("trace_action", "source_epoch")),
            Eq(A("trace_observation", "observed_state_key"),
               A("trace_action", "expected_state_key"))))
    valid_action = And(
        Eq(A("trace_action", "status"), L("emitted")),
        Eq(A("trace_action", "action_key"), _step_field(step, 2)),
        Eq(A("trace_action", "precondition_state_key"), _step_field(step, 3)),
        Eq(A("trace_action", "expected_state_key"), _step_field(step, 4)),
        Not(Eq(A("trace_action", "request_id"), L(None))),
        Not(Eq(A("trace_action", "sink_receipt_id"), L(None))),
        Eq(Count(N("trace_action", "has_action_authorization")), L(1)),
        Eq(Count(N("trace_action", "has_procedure_action_observation")), L(1)),
        valid_authorization, valid_observation)
    valid_evidence = And(
        Eq(A("program_evidence", "evidence_role"), L("simplified_program_step")),
        Eq(A("program_evidence", "revision_step_index"), V("revision_step_index")),
        Eq(A("program_evidence", "procedure_version_id"),
           StringConcat(A("proposal", "proposal_id"), L(":held-out:v1"))),
        Eq(A("program_evidence", "status"), L("receipt_verified_step_success")),
        Not(Eq(A("program_evidence", "task_context_id"), L(None))),
        Gt(Count(FilterList(
            A("evaluation", "target_context_pair"), "heldout_context",
            Eq(V("heldout_context"), A("program_evidence", "task_context_id")))),
           L(0)),
        Eq(Count(N("program_evidence", "has_step_action_request")), L(1)),
        Exists(N("program_evidence", "has_step_action_request"),
               "trace_action",
               And(Eq(A("program_evidence", "task_context_id"),
                      A("trace_action", "task_context_id")), valid_action)))
    matching_evidence = FilterList(
        N("evaluation", "has_revision_step_evidence"), "program_evidence",
        valid_evidence)
    evidence_count = Count(matching_evidence)
    contexts = MapSet(matching_evidence, "program_evidence",
                      A("program_evidence", "task_context_id"))
    reference_evidence = FilterList(
        N("evaluation", "has_revision_step_evidence"), "reference_evidence",
        And(Eq(A("reference_evidence", "evidence_role"),
               L("simplified_program_step")),
            Eq(A("reference_evidence", "revision_step_index"), L(0))))
    reference_contexts = MapSet(
        reference_evidence, "reference_evidence", A("reference_evidence", "task_context_id"))
    complete_steps = FilterList(
        step_indices, "revision_step_index",
        And(Eq(evidence_count, A("evaluation", "held_out_case_count")),
            Eq(Count(contexts), A("evaluation", "held_out_case_count")),
            Eq(contexts, reference_contexts)))
    total_evidence = Count(FilterList(
        N("evaluation", "has_revision_step_evidence"), "all_program_evidence",
        Eq(A("all_program_evidence", "evidence_role"), L("simplified_program_step"))))
    expected_total = {"type": "Times", "items": [
        Count(evaluated_program), A("evaluation", "held_out_case_count")]}
    return And(Gt(Count(evaluated_program), L(0)),
               Eq(Count(complete_steps), Count(evaluated_program)),
               Eq(total_evidence, expected_total))


def _complete_heldout_branch_trace(evaluated_program):
    """Validate one receipt-linked evidence record per held-out run and branch step."""
    branch_indices = IndexedMap(
        evaluated_program, "planned_branch_step", "branch_program_index",
        V("branch_program_index"))
    step = IndexAt(evaluated_program, V("branch_program_index"))
    valid_authorization = Exists(
        N("trace_action", "has_action_authorization"), "trace_auth",
        And(Eq(A("trace_auth", "status"), L("consumed")),
            Eq(A("trace_auth", "request_id"), A("trace_action", "request_id")),
            Eq(A("trace_auth", "action_key"), A("trace_action", "action_key")),
            Eq(A("trace_auth", "sink_route"), A("trace_action", "sink_route")),
            Eq(A("trace_auth", "source_epoch"), A("trace_action", "source_epoch"))))
    valid_observation = Exists(
        N("trace_action", "has_procedure_action_observation"), "trace_observation",
        And(Eq(A("trace_observation", "status"), L("verified")),
            Eq(A("trace_observation", "action_request_id"),
               A("trace_action", "request_id")),
            Eq(A("trace_observation", "sink_receipt_id"),
               A("trace_action", "sink_receipt_id")),
            Eq(A("trace_observation", "source_epoch"),
               A("trace_action", "source_epoch")),
            Eq(A("trace_observation", "observed_state_key"),
               A("trace_action", "expected_state_key"))))
    valid_action = And(
        Eq(A("trace_action", "status"), L("emitted")),
        Eq(A("trace_action", "action_key"), _step_field(step, 2)),
        Eq(A("trace_action", "precondition_state_key"), _step_field(step, 3)),
        Eq(A("trace_action", "expected_state_key"), _step_field(step, 4)),
        Not(Eq(A("trace_action", "request_id"), L(None))),
        Not(Eq(A("trace_action", "sink_receipt_id"), L(None))),
        Eq(Count(N("trace_action", "has_action_authorization")), L(1)),
        Eq(Count(N("trace_action", "has_procedure_action_observation")), L(1)),
        valid_authorization, valid_observation)
    valid_evidence = And(
        Eq(A("branch_evidence", "evidence_role"), L("recovery_branch")),
        Eq(A("branch_evidence", "branch_program_index"),
           V("branch_program_index")),
        Eq(A("branch_evidence", "revision_step_index"), A("proposal", "step_index")),
        Eq(A("branch_evidence", "status"), L("receipt_verified_step_success")),
        Not(Eq(A("branch_evidence", "task_context_id"), L(None))),
        Gt(Count(FilterList(
            A("evaluation", "target_context_pair"), "heldout_context",
            Eq(V("heldout_context"), A("branch_evidence", "task_context_id")))),
           L(0)),
        Eq(Count(N("branch_evidence", "has_step_action_request")), L(1)),
        Exists(N("branch_evidence", "has_step_action_request"),
               "trace_action",
               And(Eq(A("branch_evidence", "task_context_id"),
                      A("trace_action", "task_context_id")), valid_action)))
    matching_step_evidence = FilterList(
        N("evaluation", "has_revision_step_evidence"), "branch_evidence",
        valid_evidence)
    for_index_evidence_count = Count(matching_step_evidence)
    for_index_context_count = Count(MapSet(
        matching_step_evidence, "branch_evidence",
        A("branch_evidence", "task_context_id")))
    reference_evidence = FilterList(
        N("evaluation", "has_revision_step_evidence"),
        "reference_branch_evidence",
        And(Eq(A("reference_branch_evidence", "evidence_role"),
               L("recovery_branch")),
            Eq(A("reference_branch_evidence", "branch_program_index"), L(0))))
    reference_contexts = MapSet(
        reference_evidence, "reference_branch_evidence",
        A("reference_branch_evidence", "task_context_id"))
    complete_indices = FilterList(
        branch_indices, "branch_program_index",
        And(Eq(for_index_evidence_count,
               A("evaluation", "recovery_branch_dispatch_count")),
            Eq(for_index_context_count,
               A("evaluation", "recovery_branch_dispatch_count")),
            Eq(MapSet(matching_step_evidence, "branch_evidence",
                      A("branch_evidence", "task_context_id")), reference_contexts)))
    total_branch_evidence = Count(FilterList(
        N("evaluation", "has_revision_step_evidence"), "all_branch_evidence",
        Eq(A("all_branch_evidence", "evidence_role"), L("recovery_branch"))))
    expected_total = {"type": "Times", "items": [
        Count(evaluated_program),
        A("evaluation", "recovery_branch_dispatch_count")]}
    return And(Eq(Count(complete_indices), Count(evaluated_program)),
               Eq(total_branch_evidence, expected_total))


def promote_expansion_after_held_out_receipt_evaluation_rule():
    version_id = StringConcat(A("proposal", "proposal_id"), L(":held-out:v1"))
    existing = Exists(N("agent", "has_procedure_definition"), "old_version",
                      Eq(A("old_version", "version_id"), version_id))
    planned_program = A("planned_arrival", "path_program")
    evaluated_program = A("evaluation", "recovery_branch_program_term")
    branch_step = IndexAt(evaluated_program, L(0))
    final_branch_step = IndexAt(evaluated_program, {
        "type": "Minus", "a": Count(evaluated_program), "b": L(1)})
    planned_signature = MapList(planned_program, "planned_step", Vec(
        _step_field(V("planned_step"), 2), _step_field(V("planned_step"), 3),
        _step_field(V("planned_step"), 4)))
    evaluated_signature = MapList(evaluated_program, "evaluated_step", Vec(
        _step_field(V("evaluated_step"), 2), _step_field(V("evaluated_step"), 3),
        _step_field(V("evaluated_step"), 4)))
    match = [["agent", "has_process_lifting_policy", "pol"],
             ["agent", "has_procedure_revision_proposal", "proposal"],
             ["proposal", "revises_target_procedure", "parent"],
             ["proposal", "has_revision_evaluation", "evaluation"],
             ["proposal", "has_recovery_plan_candidate", "recovery_candidate"],
             ["recovery_candidate", "has_terminal_path_arrival", "planned_arrival"],
             ["proposal", "has_recovery_plan_request", "recovery_request"],
             ["recovery_request", "has_start_state", "recovery_start"],
             ["recovery_request", "has_goal_state", "recovery_goal"]]
    where = And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("proposal", "status"), L("unassessed_counterexample_candidate")),
            Eq(A("proposal", "recovery_plan_status"), L("solved")),
            Eq(A("recovery_request", "status"), L("solved")),
            Eq(A("recovery_start", "state_key"),
               A("proposal", "counterexample_state_key")),
            Eq(A("recovery_goal", "state_key"), A("proposal", "expected_state_key")),
            Eq(A("proposal", "planned_recovery_action_key"),
               A("recovery_candidate", "first_action_key")),
            Gt(Count(planned_program), L(0)),
            Eq(Count(planned_program), Count(evaluated_program)),
            Eq(planned_signature, evaluated_signature),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            _complete_heldout_branch_trace(evaluated_program),
            Or(Eq(A("evaluation", "transfer_partition_role"), L("source_witness")),
               Eq(A("evaluation", "transfer_partition_role"), L("target_held_out"))),
            Gt(A("evaluation", "held_out_case_count"), L(1)),
            Eq(A("evaluation", "receipt_verified_history_count"),
               A("evaluation", "held_out_case_count")),
            Not(Eq(IndexAt(A("evaluation", "target_context_pair"), L(0)),
                   IndexAt(A("evaluation", "target_context_pair"), L(1)))),
            Eq(A("evaluation", "all_receipts_verified"), L(True)),
            Eq(A("evaluation", "coverage_preserved"), L(True)),
            Eq(A("evaluation", "constraints_preserved"), L(True)),
            Eq(A("evaluation", "regression_count"), L(0)),
            Eq(A("evaluation", "false_activation_count"), L(0)),
            _relational_information_gate("pol", "evaluation"),
            Eq(A("evaluation", "recovery_branch_step_index"), A("proposal", "step_index")),
            Eq(A("evaluation", "recovery_branch_guard_state"),
               A("proposal", "counterexample_state_key")),
            Eq(_step_field(branch_step, 3), A("proposal", "counterexample_state_key")),
            Eq(_step_field(final_branch_step, 4), A("proposal", "expected_state_key")),
            Eq(_step_field(branch_step, 2), A("proposal", "planned_recovery_action_key")),
            Not(existing))
    effects = [["add_node_if_absent", "version", "ProcedureDefinition", {
            "procedure_id": T(version_id), "version_id": T(version_id),
            "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
            "parent_procedure_id": T(A("parent", "procedure_id")),
            "source_model_id": T(A("parent", "source_model_id")),
            "source_task_id": T(A("parent", "source_task_id")),
            "source_epoch": T(A("parent", "source_epoch")),
            "entry_state_key": T(A("parent", "entry_state_key")),
            "goal_state_key": T(A("parent", "goal_state_key")),
            "program_term": T(A("parent", "program_term")),
            "role_program_term": T(A("parent", "role_program_term")),
            "step_count": T(A("parent", "step_count")),
            "recovery_branch_step_index": T(A("evaluation", "recovery_branch_step_index")),
            "recovery_branch_guard_state": T(A("evaluation", "recovery_branch_guard_state")),
            "recovery_branch_resume_state": T(A("proposal", "expected_state_key")),
            "recovery_branch_program_term": T(A("evaluation", "recovery_branch_program_term")),
            "evidence_status": "revision_held_out_receipts_verified",
            "feedback_chain_status": "verified", "generalization_status": "unassessed",
            "executable": False,
            "revision_evaluation_id": T(A("evaluation", "evaluation_id")),
            "transfer_partition_role": T(A("evaluation", "transfer_partition_role")),
            "provenance": "held_out_receipt_verified_guarded_expansion"}],
         ["add_edge", "agent", "has_procedure_definition", "version", {}],
         ["add_edge", "proposal", "produced_revision", "version", {}],
         ["add_edge", "version", "revises_procedure", "parent", {}],
         ["set_attr", "proposal", "status", "held_out_candidate_version_created"]]
    return rule(
        "pl_promote_guarded_expansion_after_heldout_receipt_evaluation", OFFLINE_AREA, 48,
        "Create an immutable expanded version only when held-out native receipt runs verify its exact counterexample guard and reconnect to the parent's next input.",
        match, where, effects, batch=False)


def ground_expanded_recovery_step_rule():
    """Ground each guarded branch position from its paired held-out receipts."""
    branch_index = A("evidence_a", "branch_program_index")
    step_id = StringConcat(A("version", "version_id"), L(":branch:"),
                           ToJsonString(branch_index))
    instruction = IndexAt(A("version", "recovery_branch_program_term"), branch_index)
    existing = Exists(N("version", "has_recovery_branch_step"), "old_step",
                      Eq(A("old_step", "step_id"), step_id))
    return rule(
        "pl_ground_expansion_branch_from_two_heldout_receipts", OFFLINE_AREA, 52,
        "Represent an expanded recovery operation separately from the linear path only when two distinct held-out native branch runs verify its guarded input, action, resume effect, authorizations and receipts.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "produced_revision", "version"],
         ["proposal", "has_revision_evaluation", "evaluation"],
         ["evaluation", "has_revision_step_evidence", "evidence_a"],
         ["evaluation", "has_revision_step_evidence", "evidence_b"],
         ["evidence_a", "has_step_action_request", "action_a"],
         ["evidence_b", "has_step_action_request", "action_b"],
         ["action_a", "has_action_authorization", "auth_a"],
         ["action_b", "has_action_authorization", "auth_b"],
         ["action_a", "has_procedure_action_observation", "observation_a"],
         ["action_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("version", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("version", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            Eq(A("evaluation", "evidence_origin"), L("native_g3_held_out_execution")),
            Eq(A("evaluation", "recovery_branch_dispatch_count"), L(2)),
            Eq(A("evidence_a", "procedure_version_id"), A("version", "version_id")),
            Eq(A("evidence_b", "procedure_version_id"), A("version", "version_id")),
            Eq(A("evidence_a", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_b", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_a", "branch_program_index"),
               A("evidence_b", "branch_program_index")),
            Eq(A("evidence_a", "task_context_id"),
               IndexAt(A("evaluation", "target_context_pair"), L(1))),
            Eq(A("evidence_b", "task_context_id"),
               IndexAt(A("evaluation", "target_context_pair"), L(2))),
            Eq(A("evidence_a", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence_b", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence_a", "revision_step_index"), A("proposal", "step_index")),
            Eq(A("evidence_b", "revision_step_index"), A("proposal", "step_index")),
            Eq(A("action_a", "status"), L("emitted")),
            Eq(A("action_b", "status"), L("emitted")),
            Eq(A("action_a", "action_key"), _step_field(instruction, 2)),
            Eq(A("action_b", "action_key"), _step_field(instruction, 2)),
            Eq(A("action_a", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("action_b", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("action_a", "expected_state_key"), _step_field(instruction, 4)),
            Eq(A("action_b", "expected_state_key"), _step_field(instruction, 4)),
            Eq(A("action_a", "task_context_id"), A("evidence_a", "task_context_id")),
            Eq(A("action_b", "task_context_id"), A("evidence_b", "task_context_id")),
            Not(Eq(A("action_a", "request_id"), A("action_b", "request_id"))),
            Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
            Eq(A("auth_a", "status"), L("consumed")),
            Eq(A("auth_b", "status"), L("consumed")),
            Eq(A("auth_a", "request_id"), A("action_a", "request_id")),
            Eq(A("auth_b", "request_id"), A("action_b", "request_id")),
            Eq(A("observation_a", "status"), L("verified")),
            Eq(A("observation_b", "status"), L("verified")),
            Eq(A("observation_a", "action_request_id"), A("action_a", "request_id")),
            Eq(A("observation_b", "action_request_id"), A("action_b", "request_id")),
            Eq(A("observation_a", "sink_receipt_id"), A("action_a", "sink_receipt_id")),
            Eq(A("observation_b", "sink_receipt_id"), A("action_b", "sink_receipt_id")),
            Eq(A("observation_a", "observed_state_key"), _step_field(instruction, 4)),
            Eq(A("observation_b", "observed_state_key"), _step_field(instruction, 4)),
            Not(existing)),
        [["add_node_if_absent", "branch_step", "ProcedureStep", {
            "step_id": T(step_id), "step_index": 1,
            "branch_step_index": T(branch_index),
            "binding_status": "source_local_verified",
            "operation_key": T(_step_field(instruction, 2)),
            "precondition_state_key": T(_step_field(instruction, 3)),
            "expected_state_key": T(_step_field(instruction, 4)),
            "effect_duration": T(_step_field(instruction, 5)),
            "effect_values": T(_step_field(instruction, 6)),
            "required_effort": T(_step_field(instruction, 7)),
            "effect_times": T(_step_field(instruction, 8)),
            "effect_widths": T(_step_field(instruction, 9)),
            "intervention_unit": T(_step_field(instruction, 10)),
            "source_request_id": T(A("action_a", "request_id")),
            "source_receipt_id": T(A("action_a", "sink_receipt_id")),
            "source_epoch": T(A("action_a", "source_epoch")),
            "evidence_contexts": T(Vec(A("evidence_a", "task_context_id"),
                                        A("evidence_b", "task_context_id"))),
            "provenance": "guarded_expansion_branch_two_context_native_receipts"}],
         ["add_edge", "version", "has_recovery_branch_step", "branch_step", {}],
         ["add_edge", "branch_step", "derived_from_action_request", "action_a", {}],
         ["add_edge", "branch_step", "has_revision_step_evidence", "evidence_a", {}],
         ["add_edge", "branch_step", "has_revision_step_evidence", "evidence_b", {}]],
        batch=False)


def qualify_target_revision_as_source_witness_rule():
    """Require a second, disjoint receipt evaluation before onward transfer."""
    return rule(
        "pl_requalify_expanded_target_revision_from_fresh_source_witness",
        OFFLINE_AREA, 49,
        "Requalify an expanded target revision as a source only after fresh disjoint branch contexts pass with native receipts.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "produced_revision", "revision"],
         ["proposal", "has_revision_evaluation", "prior"],
         ["proposal", "has_revision_evaluation", "witness"],
         ["revision", "has_recovery_branch_step", "branch"],
         ["branch", "has_revision_step_evidence", "evidence_a"],
         ["branch", "has_revision_step_evidence", "evidence_b"],
         ["evidence_a", "has_step_action_request", "action_a"],
         ["evidence_b", "has_step_action_request", "action_b"],
         ["action_a", "has_action_authorization", "auth_a"],
         ["action_b", "has_action_authorization", "auth_b"],
         ["action_a", "has_procedure_action_observation", "observation_a"],
         ["action_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(),
            Eq(A("revision", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("revision", "status"), L("candidate")),
            Eq(A("revision", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("revision", "feedback_chain_status"), L("verified")),
            Eq(A("revision", "transfer_partition_role"), L("target_held_out")),
            Eq(A("prior", "evaluation_id"), A("revision", "revision_evaluation_id")),
            Eq(A("prior", "transfer_partition_role"), L("target_held_out")),
            Eq(A("prior", "status"), L("held_out_evaluation_passed")),
            Eq(A("witness", "status"), L("held_out_evaluation_passed")),
            Eq(A("witness", "transfer_partition_role"), L("source_witness")),
            Gt(A("witness", "held_out_case_count"), L(1)),
            Eq(A("witness", "receipt_verified_history_count"),
               A("witness", "held_out_case_count")),
            Gt(Count(N("revision", "has_recovery_branch_step")), L(0)),
            Eq(Count(N("revision", "has_recovery_branch_step")),
               Count(A("revision", "recovery_branch_program_term"))),
            Eq(Count(N("witness", "has_revision_step_evidence")),
               {"type": "Times", "items": [
                   A("witness", "held_out_case_count"),
                   Count(N("revision", "has_recovery_branch_step"))]}),
            _all_branch_positions_have_context_receipts(
                "revision", "witness", 0, "fresh_a"),
            _all_branch_positions_have_context_receipts(
                "revision", "witness", 1, "fresh_b"),
            Eq(A("witness", "recovery_branch_dispatch_count"),
               A("witness", "held_out_case_count")),
            Eq(A("witness", "all_receipts_verified"), L(True)),
            Eq(A("witness", "coverage_preserved"), L(True)),
            Eq(A("witness", "constraints_preserved"), L(True)),
            Eq(A("witness", "regression_count"), L(0)),
            Eq(A("witness", "false_activation_count"), L(0)),
            Not(Eq(IndexAt(A("witness", "target_context_pair"), L(0)),
                   IndexAt(A("witness", "target_context_pair"), L(1)))),
            Eq(Count(FilterList(
                A("witness", "target_context_pair"), "new_context",
                {"type": "In", "member": V("new_context"),
                 "container": A("prior", "target_context_pair")})), L(0)),
            Eq(A("witness", "recovery_branch_step_index"),
               A("revision", "recovery_branch_step_index")),
            Eq(A("branch", "binding_status"), L("source_local_verified")),
            Eq(A("evidence_a", "task_context_id"),
               IndexAt(A("witness", "target_context_pair"), L(0))),
            Eq(A("evidence_b", "task_context_id"),
               IndexAt(A("witness", "target_context_pair"), L(1))),
            Exists(N("witness", "has_revision_step_evidence"), "linked_witness_a",
                   And(Eq(A("linked_witness_a", "task_context_id"),
                          A("evidence_a", "task_context_id")),
                       Eq(A("linked_witness_a", "evidence_role"), L("recovery_branch")),
                       Eq(A("linked_witness_a", "status"),
                          L("receipt_verified_step_success")),
                       Eq(A("linked_witness_a", "procedure_version_id"),
                          A("revision", "version_id")),
                       Eq(A("linked_witness_a", "revision_step_index"),
                          A("revision", "recovery_branch_step_index")),
            Eq(A("linked_witness_a", "branch_program_index"),
               A("branch", "branch_step_index")))),
            Exists(N("witness", "has_revision_step_evidence"), "linked_witness_b",
                   And(Eq(A("linked_witness_b", "task_context_id"),
                          A("evidence_b", "task_context_id")),
                       Eq(A("linked_witness_b", "evidence_role"), L("recovery_branch")),
                       Eq(A("linked_witness_b", "status"),
                          L("receipt_verified_step_success")),
                       Eq(A("linked_witness_b", "procedure_version_id"),
                          A("revision", "version_id")),
                       Eq(A("linked_witness_b", "revision_step_index"),
                          A("revision", "recovery_branch_step_index")),
            Eq(A("linked_witness_b", "branch_program_index"),
               A("branch", "branch_step_index")))),
            Eq(A("evidence_a", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_b", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_a", "procedure_version_id"), A("revision", "version_id")),
            Eq(A("evidence_b", "procedure_version_id"), A("revision", "version_id")),
            Eq(A("evidence_a", "revision_step_index"),
               A("revision", "recovery_branch_step_index")),
            Eq(A("evidence_b", "revision_step_index"),
               A("revision", "recovery_branch_step_index")),
            Eq(A("evidence_a", "branch_program_index"),
               A("branch", "branch_step_index")),
            Eq(A("evidence_b", "branch_program_index"),
               A("branch", "branch_step_index")),
            Not(Eq(A("evidence_a", "task_context_id"),
                   A("evidence_b", "task_context_id"))),
            Eq(A("evidence_a", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence_b", "status"), L("receipt_verified_step_success")),
            Not(Eq(A("action_a", "request_id"), A("action_b", "request_id"))),
            Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
            *_branch_receipt_conditions(
                "evidence_a", "action_a", "auth_a", "observation_a", "branch"),
            *_branch_receipt_conditions(
                "evidence_b", "action_b", "auth_b", "observation_b", "branch")),
        [["add_edge", "revision", "has_revision_evaluation", "witness", {}],
         ["set_attr", "revision", "transfer_partition_role", "source_witness"],
         ["set_attr", "revision", "source_witness_evaluation_id",
          T(A("witness", "evaluation_id"))],
         ["set_attr", "revision", "source_witness_context_pair",
          T(A("witness", "target_context_pair"))],
         ["set_attr", "branch", "source_request_id", T(A("action_a", "request_id"))],
         ["set_attr", "branch", "source_receipt_id", T(A("action_a", "sink_receipt_id"))],
         ["set_attr", "branch", "source_epoch", T(A("action_a", "source_epoch"))],
         ["set_attr", "branch", "evidence_contexts",
          T(A("witness", "target_context_pair"))]],
        batch=False)


def qualify_simplified_target_revision_as_source_witness_rule():
    """Require fresh native evidence for every step before reuse of a shortened path."""
    contexts = A("witness", "target_context_pair")
    expected_evidence_count = {"type": "Times", "items": [
        Count(N("revision", "has_procedure_step")),
        A("witness", "held_out_case_count") ]}

    def step_has_context_receipt(step, context, suffix):
        evidence = f"{suffix}_evidence"
        action = f"{suffix}_action"
        auth = f"{suffix}_auth"
        observation = f"{suffix}_observation"
        return Exists(
            N("witness", "has_revision_step_evidence"), evidence,
            And(Eq(A(evidence, "task_context_id"), context),
                Eq(A(evidence, "evidence_role"), L("simplified_program_step")),
                Eq(A(evidence, "procedure_version_id"), A("revision", "version_id")),
                Eq(A(evidence, "revision_step_index"),
                   {"type": "Minus", "a": A(step, "step_index"), "b": L(1)}),
                Eq(A(evidence, "status"), L("receipt_verified_step_success")),
                Eq(Count(N(evidence, "has_step_action_request")), L(1)),
                Exists(N(evidence, "has_step_action_request"), action,
                       And(Eq(A(action, "task_context_id"), context),
                           Eq(A(action, "status"), L("emitted")),
                           Eq(A(action, "action_key"), A(step, "operation_key")),
                           Eq(A(action, "precondition_state_key"),
                              A(step, "precondition_state_key")),
                           Eq(A(action, "expected_state_key"),
                              A(step, "expected_state_key")),
                           Not(Eq(A(action, "request_id"), L(None))),
                           Not(Eq(A(action, "sink_receipt_id"), L(None))),
                           Eq(Count(N(action, "has_action_authorization")), L(1)),
                           Eq(Count(N(action, "has_procedure_action_observation")), L(1)),
                           Exists(N(action, "has_action_authorization"), auth,
                                  Exists(N(action, "has_procedure_action_observation"),
                                         observation,
                                         And(Eq(A(auth, "status"), L("consumed")),
                                             Eq(A(auth, "request_id"),
                                                A(action, "request_id")),
                                             Eq(A(auth, "action_key"),
                                                A(action, "action_key")),
                                             Eq(A(auth, "sink_route"),
                                                A(action, "sink_route")),
                                             Eq(A(auth, "source_epoch"),
                                                A(action, "source_epoch")),
                                             Eq(A(observation, "status"), L("verified")),
                                             Eq(A(observation, "action_request_id"),
                                                A(action, "request_id")),
                                             Eq(A(observation, "sink_receipt_id"),
                                                A(action, "sink_receipt_id")),
                                             Eq(A(observation, "source_epoch"),
                                                A(action, "source_epoch")),
                                             Eq(A(observation, "observed_state_key"),
                                                A(step, "expected_state_key")))))))))

    complete_step_contexts = FilterList(
        N("revision", "has_procedure_step"), "step",
        And(step_has_context_receipt("step", IndexAt(contexts, L(0)), "fresh_a"),
            step_has_context_receipt("step", IndexAt(contexts, L(1)), "fresh_b")))
    return rule(
        "pl_requalify_simplified_target_revision_from_fresh_step_receipts",
        OFFLINE_AREA, 49,
        "Allow a simplified revision to become a source only after every retained step succeeds with native receipts in two fresh contexts disjoint from its target evaluation.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "produced_revision", "revision"],
         ["agent", "has_procedure_definition", "revision"],
         ["revision", "has_revision_evaluation", "prior"],
         ["revision", "has_revision_evaluation", "witness"],
         ["revision", "has_procedure_step", "step"],
         ["witness", "has_revision_step_evidence", "anchor_evidence"],
         ["anchor_evidence", "has_step_action_request", "anchor_action"],
         ["anchor_action", "has_action_authorization", "anchor_auth"],
         ["anchor_action", "has_procedure_action_observation", "anchor_observation"]],
        And(policy_on(),
            Eq(A("pol", "branch_transfer_enabled"), L(1.0)),
            Eq(A("revision", "revision_kind"), L("simplify_remove_step")),
            Eq(A("revision", "revision_proposal_id"), A("proposal", "proposal_id")),
            Eq(A("revision", "status"), L("candidate")),
            Eq(A("revision", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("revision", "feedback_chain_status"), L("verified")),
            Eq(A("revision", "transfer_partition_role"), L("target_held_out")),
            Eq(A("prior", "evaluation_id"), A("revision", "revision_evaluation_id")),
            Eq(A("prior", "transfer_partition_role"), L("target_held_out")),
            Eq(A("prior", "status"), L("held_out_evaluation_passed")),
            Eq(A("witness", "status"), L("held_out_evaluation_passed")),
            Eq(A("witness", "transfer_partition_role"), L("source_witness")),
            Gt(A("witness", "held_out_case_count"), L(1)),
            Eq(A("witness", "receipt_verified_history_count"),
               A("witness", "held_out_case_count")),
            Eq(A("witness", "all_receipts_verified"), L(True)),
            Eq(A("witness", "coverage_preserved"), L(True)),
            Eq(A("witness", "constraints_preserved"), L(True)),
            Eq(A("witness", "regression_count"), L(0)),
            Eq(A("witness", "false_activation_count"), L(0)),
            Not(Exists(N("proposal", "has_revision_evaluation"), "nonpassed_evaluation",
                       Not(Eq(A("nonpassed_evaluation", "status"),
                              L("held_out_evaluation_passed"))))),
            Eq(Count(contexts), L(2)),
            Not(Eq(IndexAt(contexts, L(0)), IndexAt(contexts, L(1)))),
            Eq(A("anchor_evidence", "task_context_id"), IndexAt(contexts, L(0))),
            Eq(A("anchor_evidence", "evidence_role"), L("simplified_program_step")),
            Eq(A("anchor_evidence", "procedure_version_id"),
               A("revision", "version_id")),
            Eq(A("anchor_evidence", "revision_step_index"),
               {"type": "Minus", "a": A("step", "step_index"), "b": L(1)}),
            Eq(A("anchor_evidence", "status"), L("receipt_verified_step_success")),
            Eq(A("anchor_action", "task_context_id"),
               A("anchor_evidence", "task_context_id")),
            Eq(A("anchor_action", "status"), L("emitted")),
            Eq(A("anchor_action", "action_key"), A("step", "operation_key")),
            Eq(A("anchor_action", "precondition_state_key"),
               A("step", "precondition_state_key")),
            Eq(A("anchor_action", "expected_state_key"), A("step", "expected_state_key")),
            Eq(A("anchor_action", "sink_receipt_id"),
               A("anchor_observation", "sink_receipt_id")),
            Eq(A("anchor_auth", "status"), L("consumed")),
            Eq(A("anchor_auth", "request_id"), A("anchor_action", "request_id")),
            Eq(A("anchor_auth", "action_key"), A("anchor_action", "action_key")),
            Eq(A("anchor_auth", "sink_route"), A("anchor_action", "sink_route")),
            Eq(A("anchor_auth", "source_epoch"), A("anchor_action", "source_epoch")),
            Eq(A("anchor_observation", "status"), L("verified")),
            Eq(A("anchor_observation", "action_request_id"),
               A("anchor_action", "request_id")),
            Eq(A("anchor_observation", "source_epoch"),
               A("anchor_action", "source_epoch")),
            Eq(A("anchor_observation", "observed_state_key"),
               A("step", "expected_state_key")),
            Eq(Count(FilterList(contexts, "fresh_context",
                                {"type": "In", "member": V("fresh_context"),
                                 "container": A("prior", "target_context_pair")})), L(0)),
            Eq(Count(N("revision", "has_procedure_step")),
               A("revision", "step_count")),
            Eq(Count(complete_step_contexts),
               Count(N("revision", "has_procedure_step"))),
            Eq(Count(FilterList(N("witness", "has_revision_step_evidence"),
                                "all_simplified_evidence",
                                Eq(A("all_simplified_evidence", "evidence_role"),
                                   L("simplified_program_step")))),
               expected_evidence_count)),
        [["set_attr", "revision", "transfer_partition_role", "source_witness"],
         ["set_attr", "revision", "source_witness_evaluation_id",
          T(A("witness", "evaluation_id"))],
         ["set_attr", "revision", "source_witness_context_pair", T(contexts)],
         ["add_edge", "step", "has_revision_step_evidence", "anchor_evidence", {}],
         ["set_attr", "step", "source_request_id", T(A("anchor_action", "request_id"))],
         ["set_attr", "step", "source_receipt_id",
          T(A("anchor_action", "sink_receipt_id"))],
         ["set_attr", "step", "source_epoch", T(A("anchor_action", "source_epoch"))]],
        batch=False)


def ground_simplified_recovery_step_rule():
    """Rebase each expanded parent's branch position after simplifying its path."""
    branch_index = A("parent_branch", "branch_step_index")
    step_id = StringConcat(A("version", "version_id"), L(":branch:"),
                           ToJsonString(branch_index))
    instruction = IndexAt(A("version", "recovery_branch_program_term"), branch_index)
    existing = Exists(N("version", "has_recovery_branch_step"), "old_step",
                      Eq(A("old_step", "step_id"), step_id))
    return rule(
        "pl_reground_recovery_branch_after_main_path_simplification",
        OFFLINE_AREA, 53,
        "Retain an expanded parent's recovery branch after simplification only when two distinct held-out native branch runs verify the rebased guard, action, resume effect, consumed authorizations and receipts.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "revises_target_procedure", "parent"],
         ["parent", "has_recovery_branch_step", "parent_branch"],
         ["proposal", "produced_revision", "version"],
         ["proposal", "has_revision_evaluation", "evaluation"],
         ["evaluation", "has_revision_step_evidence", "evidence_a"],
         ["evaluation", "has_revision_step_evidence", "evidence_b"],
         ["evidence_a", "has_step_action_request", "action_a"],
         ["evidence_b", "has_step_action_request", "action_b"],
         ["action_a", "has_action_authorization", "auth_a"],
         ["action_b", "has_action_authorization", "auth_b"],
         ["action_a", "has_procedure_action_observation", "observation_a"],
         ["action_b", "has_procedure_action_observation", "observation_b"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
            Eq(A("parent", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("version", "status"), L("candidate")),
            Eq(A("version", "revision_kind"), L("simplify_remove_step")),
            Eq(A("version", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            Eq(A("evaluation", "evidence_origin"), L("native_g3_held_out_execution")),
            Eq(A("evaluation", "recovery_branch_dispatch_count"), L(2)),
            Eq(A("evaluation", "recovery_branch_step_index"),
               A("version", "recovery_branch_step_index")),
            Eq(A("evaluation", "recovery_branch_guard_state"),
               A("parent", "recovery_branch_guard_state")),
            Eq(A("evaluation", "recovery_branch_resume_state"),
               A("parent", "recovery_branch_resume_state")),
            Eq(A("evidence_a", "branch_program_index"), branch_index),
            Eq(A("evidence_b", "branch_program_index"), branch_index),
            Eq(A("parent_branch", "operation_key"), _step_field(instruction, 2)),
            Eq(A("parent_branch", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("parent_branch", "expected_state_key"), _step_field(instruction, 4)),
            Eq(A("evidence_a", "procedure_version_id"), A("version", "version_id")),
            Eq(A("evidence_b", "procedure_version_id"), A("version", "version_id")),
            Eq(A("evidence_a", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_b", "evidence_role"), L("recovery_branch")),
            Eq(A("evidence_a", "task_context_id"),
               IndexAt(A("evaluation", "target_context_pair"), L(1))),
            Eq(A("evidence_b", "task_context_id"),
               IndexAt(A("evaluation", "target_context_pair"), L(2))),
            Eq(A("evidence_a", "revision_step_index"),
               A("version", "recovery_branch_step_index")),
            Eq(A("evidence_b", "revision_step_index"),
               A("version", "recovery_branch_step_index")),
            Eq(A("evidence_a", "status"), L("receipt_verified_step_success")),
            Eq(A("evidence_b", "status"), L("receipt_verified_step_success")),
            Not(Eq(A("evidence_a", "task_context_id"),
                   A("evidence_b", "task_context_id"))),
            Eq(A("action_a", "status"), L("emitted")),
            Eq(A("action_b", "status"), L("emitted")),
            Eq(A("action_a", "action_key"), _step_field(instruction, 2)),
            Eq(A("action_b", "action_key"), _step_field(instruction, 2)),
            Eq(A("action_a", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("action_b", "precondition_state_key"), _step_field(instruction, 3)),
            Eq(A("action_a", "expected_state_key"), _step_field(instruction, 4)),
            Eq(A("action_b", "expected_state_key"), _step_field(instruction, 4)),
            Not(Eq(A("action_a", "request_id"), A("action_b", "request_id"))),
            Not(Eq(A("action_a", "sink_receipt_id"), A("action_b", "sink_receipt_id"))),
            Eq(A("auth_a", "status"), L("consumed")),
            Eq(A("auth_b", "status"), L("consumed")),
            Eq(A("auth_a", "request_id"), A("action_a", "request_id")),
            Eq(A("auth_b", "request_id"), A("action_b", "request_id")),
            Eq(A("auth_a", "action_key"), A("action_a", "action_key")),
            Eq(A("auth_b", "action_key"), A("action_b", "action_key")),
            Eq(A("auth_a", "sink_route"), A("action_a", "sink_route")),
            Eq(A("auth_b", "sink_route"), A("action_b", "sink_route")),
            Eq(A("auth_a", "source_epoch"), A("action_a", "source_epoch")),
            Eq(A("auth_b", "source_epoch"), A("action_b", "source_epoch")),
            Eq(A("observation_a", "status"), L("verified")),
            Eq(A("observation_b", "status"), L("verified")),
            Eq(A("observation_a", "action_request_id"), A("action_a", "request_id")),
            Eq(A("observation_b", "action_request_id"), A("action_b", "request_id")),
            Eq(A("observation_a", "sink_receipt_id"), A("action_a", "sink_receipt_id")),
            Eq(A("observation_b", "sink_receipt_id"), A("action_b", "sink_receipt_id")),
            Eq(A("observation_a", "source_epoch"), A("action_a", "source_epoch")),
            Eq(A("observation_b", "source_epoch"), A("action_b", "source_epoch")),
            Eq(A("observation_a", "observed_state_key"), _step_field(instruction, 4)),
            Eq(A("observation_b", "observed_state_key"), _step_field(instruction, 4)),
            Not(existing)),
        [["add_node_if_absent", "branch_step", "ProcedureStep", {
            "step_id": T(step_id), "step_index": 1,
            "branch_step_index": T(branch_index),
            "binding_status": "source_local_verified",
            "operation_key": T(_step_field(instruction, 2)),
            "precondition_state_key": T(_step_field(instruction, 3)),
            "expected_state_key": T(_step_field(instruction, 4)),
            "effect_duration": T(_step_field(instruction, 5)),
            "effect_values": T(_step_field(instruction, 6)),
            "required_effort": T(_step_field(instruction, 7)),
            "effect_times": T(_step_field(instruction, 8)),
            "effect_widths": T(_step_field(instruction, 9)),
            "intervention_unit": T(_step_field(instruction, 10)),
            "source_request_id": T(A("action_a", "request_id")),
            "source_receipt_id": T(A("action_a", "sink_receipt_id")),
            "source_epoch": T(A("action_a", "source_epoch")),
            "evidence_contexts": T(Vec(A("evidence_a", "task_context_id"),
                                        A("evidence_b", "task_context_id"))),
            "provenance": "simplified_parent_branch_two_context_native_receipts"}],
         ["add_edge", "version", "has_recovery_branch_step", "branch_step", {}],
         ["add_edge", "branch_step", "inherited_from_parent_step", "parent_branch", {}],
         ["add_edge", "branch_step", "derived_from_action_request", "action_a", {}],
         ["add_edge", "branch_step", "has_revision_step_evidence", "evidence_a", {}],
         ["add_edge", "branch_step", "has_revision_step_evidence", "evidence_b", {}]],
        batch=False)


def retain_expanded_main_path_receipts_rule(imagined_observation=False):
    observation_edge = ("has_action_observation" if imagined_observation else
                        "has_procedure_action_observation")
    program_index = {"type": "Minus", "a": A("step", "step_index"), "b": L(1)}
    program_step = IndexAt(A("parent", "program_term"), program_index)
    rule_name = ("pl_retain_parent_receipt_steps_on_expanded_main_path_from_imagined_observation"
                 if imagined_observation else
                 "pl_retain_parent_receipt_steps_on_expanded_main_path")
    profile_count = Count(N("source_action", "has_action_profile_observation"))
    measured_profile = Exists(
        N("source_action", "has_action_profile_observation"), "source_profile",
        And(Eq(A("source_profile", "status"), L("verified")),
            Eq(A("source_profile", "evidence_origin"), L("native_sink_measurement")),
            Eq(A("source_profile", "action_request_id"), A("source_action", "request_id")),
            Eq(A("source_profile", "sink_receipt_id"), A("source_action", "sink_receipt_id")),
            Eq(A("source_profile", "source_epoch"), A("source_action", "source_epoch")),
            Eq(A("source_profile", "observed_state_key"), A("step", "expected_state_key")),
            Eq(A("source_profile", "observed_duration"), A("step", "effect_duration")),
            Eq(A("source_profile", "observed_effort"), A("step", "required_effort")),
            Eq(A("source_profile", "observed_intervention_unit"),
               A("step", "intervention_unit"))))
    profile_matches = Or(
        And(Eq(profile_count, L(0)),
            Eq(A("step", "effect_duration"), _step_field(program_step, 5)),
            Eq(A("step", "effect_values"), _step_field(program_step, 6)),
            Eq(A("step", "required_effort"), _step_field(program_step, 7)),
            Eq(A("step", "intervention_unit"), _step_field(program_step, 10))),
        And(Eq(profile_count, L(1)), measured_profile))
    existing = Exists(N("version", "has_procedure_step"), "old_step",
                      Eq(V("old_step"), V("step")))
    return rule(
        rule_name, OFFLINE_AREA, 49,
        "Retain the parent's exact receipt-linked main-path steps on an expanded revision whose linear program is unchanged; compare action and state bindings while preserving the same measured step record, and keep the new guarded branch separate.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "version"],
         ["version", "revises_procedure", "parent"],
         ["parent", "has_procedure_step", "step"],
         ["step", "derived_from_action_request", "source_action"],
         ["source_action", "has_action_authorization", "source_auth"],
         ["source_action", observation_edge, "source_obs"]],
        And(policy_on(),
            Eq(A("version", "status"), L("candidate")),
            Eq(A("version", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("version", "evidence_status"), L("revision_held_out_receipts_verified")),
            Eq(A("version", "step_count"), A("parent", "step_count")),
            Eq(A("version", "program_term"), A("parent", "program_term")),
            Eq(A("step", "binding_status"), L("source_local_verified")),
            Eq(A("step", "operation_key"), _step_field(program_step, 2)),
            Eq(A("step", "precondition_state_key"), _step_field(program_step, 3)),
            Eq(A("step", "expected_state_key"), _step_field(program_step, 4)),
            profile_matches,
            Eq(A("source_action", "status"), L("emitted")),
            Eq(A("source_action", "request_id"), A("step", "source_request_id")),
            Eq(A("source_action", "action_key"), A("step", "operation_key")),
            Eq(A("source_action", "sink_receipt_id"), A("step", "source_receipt_id")),
            Eq(A("source_action", "source_epoch"), A("step", "source_epoch")),
            Eq(A("source_auth", "status"), L("consumed")),
            Eq(A("source_auth", "request_id"), A("source_action", "request_id")),
            Eq(A("source_auth", "action_key"), A("source_action", "action_key")),
            Eq(A("source_auth", "sink_route"), A("source_action", "sink_route")),
            Eq(A("source_auth", "source_epoch"), A("source_action", "source_epoch")),
            Eq(A("source_obs", "status"), L("verified")),
            Eq(A("source_obs", "action_request_id"), A("source_action", "request_id")),
            Eq(A("source_obs", "sink_receipt_id"), A("source_action", "sink_receipt_id")),
            Eq(A("source_obs", "source_epoch"), A("source_action", "source_epoch")),
            Eq(A("source_obs", "observed_state_key"), A("step", "expected_state_key")),
            not_none(A("step", "source_receipt_id")),
            not_none(A("step", "source_request_id")),
            Not(existing)),
        [["add_edge", "version", "has_procedure_step", "step", {}]],
        batch=False)


def retain_steps_on_qualified_expansion_path_rule():
    """Materialize path steps after the exact inherited binding qualifies."""
    existing = Exists(
        N("revision", "has_procedure_step"), "existing_step",
        Eq(V("existing_step"), V("step")))
    return rule(
        "pl_retain_parent_steps_after_qualified_expansion_path",
        OFFLINE_AREA, 58,
        "After an exact expanded path has qualified through its independently qualified parent and target-qualified recovery branch, attach the parent's receipt-linked steps to the revision so invocation can resolve their authority scopes.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_definition", "revision"],
         ["revision", "revises_procedure", "parent"],
         ["agent", "has_procedure_program_binding", "binding"],
         ["binding", "has_target_procedure", "revision"],
         ["binding", "inherits_parent_path_binding", "parent_binding"],
         ["parent_binding", "has_target_procedure", "parent"],
         ["parent_binding", "has_binding_qualification", "parent_qualification"],
         ["parent", "has_procedure_step", "step"]],
        And(policy_on(),
            Eq(A("revision", "status"), L("candidate")),
            Eq(A("revision", "revision_kind"), L("expand_guarded_recovery_branch")),
            Eq(A("revision", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("revision", "program_term"), A("parent", "program_term")),
            Eq(A("revision", "role_program_term"), A("parent", "role_program_term")),
            Eq(A("binding", "status"), L("target_qualified")),
            Eq(A("binding", "binding_status"), L("expanded_parent_path_qualified")),
            Eq(A("binding", "execution_eligible"), L(True)),
            Eq(A("binding", "executable"), L(True)),
            Eq(A("parent_binding", "status"), L("target_qualified")),
            Eq(A("parent_binding", "execution_eligible"), L(True)),
            Eq(A("parent_binding", "executable"), L(True)),
            Eq(A("parent_qualification", "status"),
               L("qualified_from_independent_target_histories")),
            Eq(A("parent_binding", "matched_target_start_index"), L(0)),
            Eq(A("parent_binding", "matched_target_step_count"), A("parent", "step_count")),
            Eq(A("step", "binding_status"), L("source_local_verified")),
            _authority_scope_step_gate("pol", "step"),
            Not(existing)),
        [["add_edge", "revision", "has_procedure_step", "step", {}]],
        batch=False)


def retain_unchanged_simplified_step_lineage_rule(imagined_observation=False):
    """Copy receipt lineage only for unchanged, non-rebased retained steps."""
    observation_edge = ("has_action_observation" if imagined_observation else
                        "has_procedure_action_observation")
    other_observation_edge = ("has_procedure_action_observation" if imagined_observation else
                              "has_action_observation")
    rule_name = ("pl_retain_unchanged_steps_after_simplification_from_imagined_observation"
                 if imagined_observation else
                 "pl_retain_unchanged_steps_after_simplification")
    old_index = {"type": "Minus", "a": A("source_step", "step_index"), "b": L(1)}
    omitted_index = A("proposal", "omitted_step_index")
    new_index = IfThenElse(Gt(old_index, omitted_index),
                           {"type": "Minus", "a": old_index, "b": L(1)}, old_index)
    parent_instruction = IndexAt(A("parent", "program_term"), old_index)
    revised_instruction = IndexAt(A("version", "program_term"), new_index)
    existing = Exists(N("version", "has_procedure_step"), "old_step",
                      And(Eq(A("old_step", "step_index"),
                             {"type": "Plus", "items": [new_index, L(1)]}),
                          Eq(A("old_step", "operation_key"),
                             _step_field(revised_instruction, 2))))
    instruction_fields = (2, 3, 4, 5, 6, 7, 8, 9, 10)
    semantic_match = And(*[
        Eq(_step_field(parent_instruction, field),
           _step_field(revised_instruction, field))
        for field in instruction_fields
    ])
    source_step_match = And(
        Eq(A("source_step", "operation_key"), _step_field(parent_instruction, 2)),
        Eq(A("source_step", "precondition_state_key"), _step_field(parent_instruction, 3)),
        Eq(A("source_step", "expected_state_key"), _step_field(parent_instruction, 4)))
    return rule(
        rule_name,
        OFFLINE_AREA, 50,
        "Carry a parent's receipt lineage across a step removal only for non-first retained instructions whose full action, state and profile fields are unchanged; the rebased first instruction requires fresh held-out evidence.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "produced_revision", "version"],
         ["proposal", "revises_target_procedure", "parent"],
         ["parent", "has_procedure_step", "source_step"],
         ["source_step", "derived_from_action_request", "source_action"],
         ["source_action", "has_action_authorization", "source_auth"],
         ["source_action", observation_edge, "source_obs"]],
        And(policy_on(),
            Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
            Eq(A("version", "status"), L("candidate")),
            Eq(A("version", "evidence_status"),
               L("revision_held_out_receipts_verified")),
            Eq(A("version", "revision_kind"), L("simplify_remove_step")),
            Eq(A("source_step", "binding_status"), L("source_local_verified")),
            Gte(old_index, L(0)), Lt(old_index, A("parent", "step_count")),
            Not(Eq(old_index, omitted_index)), Gt(new_index, L(0)),
            Lt(new_index, A("version", "step_count")),
            # The parent/revision terms are authoritative for full instruction
            # equality. ProcedureStep profile fields are materialized from
            # observations and may use a normalized representation, so they
            # must not be compared a second time against the term.
            semantic_match, source_step_match,
            Eq(A("source_action", "status"), L("emitted")),
            Eq(Count(N("source_action", "has_action_authorization")), L(1)),
            Eq(Count(N("source_action", observation_edge)), L(1)),
            Eq(Count(N("source_action", other_observation_edge)), L(0)),
            Eq(A("source_action", "request_id"), A("source_step", "source_request_id")),
            Eq(A("source_action", "action_key"), A("source_step", "operation_key")),
            Eq(A("source_action", "sink_receipt_id"), A("source_step", "source_receipt_id")),
            Eq(A("source_action", "source_epoch"), A("source_step", "source_epoch")),
            Eq(A("source_auth", "status"), L("consumed")),
            Eq(A("source_auth", "request_id"), A("source_action", "request_id")),
            Eq(A("source_auth", "action_key"), A("source_action", "action_key")),
            Eq(A("source_auth", "sink_route"), A("source_action", "sink_route")),
            Eq(A("source_auth", "source_epoch"), A("source_action", "source_epoch")),
            Eq(A("source_obs", "status"), L("verified")),
            Eq(A("source_obs", "action_request_id"), A("source_action", "request_id")),
            Eq(A("source_obs", "sink_receipt_id"), A("source_action", "sink_receipt_id")),
            Eq(A("source_obs", "source_epoch"), A("source_action", "source_epoch")),
            Eq(A("source_obs", "observed_state_key"), A("source_step", "expected_state_key")),
            not_none(A("source_step", "source_receipt_id")),
            not_none(A("source_step", "source_request_id")), Not(existing)),
        [["add_node_if_absent", "revised_step", "ProcedureStep", {
            "step_id": T(StringConcat(A("version", "version_id"), L(":step:"),
                                      ToJsonString(new_index))),
            "step_index": T({"type": "Plus", "items": [new_index, L(1)]}),
            "binding_status": "source_local_verified",
            "operation_key": T(A("source_step", "operation_key")),
            "precondition_state_key": T(A("source_step", "precondition_state_key")),
            "expected_state_key": T(A("source_step", "expected_state_key")),
            "effect_duration": T(A("source_step", "effect_duration")),
            "effect_values": T(A("source_step", "effect_values")),
            "required_effort": T(A("source_step", "required_effort")),
            "effect_times": T(A("source_step", "effect_times")),
            "effect_widths": T(A("source_step", "effect_widths")),
            "intervention_unit": T(A("source_step", "intervention_unit")),
            "source_request_id": T(A("source_step", "source_request_id")),
            "source_receipt_id": T(A("source_step", "source_receipt_id")),
            "source_epoch": T(A("source_step", "source_epoch")),
            "provenance": "unchanged_step_inherited_across_simplification"}],
         ["add_edge", "version", "has_procedure_step", "revised_step", {}],
         ["add_edge", "revised_step", "derived_from_action_request", "source_action", {}],
         ["add_edge", "revised_step", "inherited_from_parent_step", "source_step", {}]],
        batch=False)


def qualify_simplified_version_for_recall_rule():
    binding_id = StringConcat(L("procedure-local-revision-binding:"), A("version", "version_id"))
    existing = Exists(N("agent", "has_procedure_program_binding"), "old_binding",
                      Eq(A("old_binding", "binding_id"), binding_id))
    return rule(
        "pl_qualify_simplified_version_for_local_recall", OFFLINE_AREA, 47,
        "Make a simplified candidate available to the generic invocation consumer only when its own revised version has multiple held-out receipt-verified successes.",
        [["agent", "has_process_lifting_policy", "pol"],
         ["agent", "has_procedure_revision_proposal", "proposal"],
         ["proposal", "produced_revision", "version"],
         ["proposal", "has_revision_evaluation", "evaluation"]],
        And(policy_on(),
            Or(Eq(A("proposal", "revision_kind"), L("simplify_remove_step")),
               Eq(A("proposal", "revision_kind"), L("expand_guarded_recovery_branch"))),
            Eq(A("proposal", "status"), L("held_out_candidate_version_created")),
            Eq(A("version", "status"), L("candidate")),
            Eq(A("version", "evidence_status"), L("revision_held_out_receipts_verified")),
            Eq(A("evaluation", "status"), L("held_out_evaluation_passed")),
            Gt(A("evaluation", "held_out_case_count"), L(1)),
            Eq(A("evaluation", "receipt_verified_history_count"),
               A("evaluation", "held_out_case_count")),
            Not(Eq(IndexAt(A("evaluation", "target_context_pair"), L(0)),
                   IndexAt(A("evaluation", "target_context_pair"), L(1)))),
            Eq(A("evaluation", "all_receipts_verified"), L(True)),
            Eq(A("evaluation", "coverage_preserved"), L(True)),
            Eq(A("evaluation", "constraints_preserved"), L(True)),
            Eq(A("evaluation", "regression_count"), L(0)),
            Eq(A("evaluation", "false_activation_count"), L(0)),
            Not(existing)),
        [["add_node_if_absent", "binding", "ProcedureProgramBinding", {
            "binding_id": T(binding_id),
            "status": "target_qualified", "binding_status": "revised_version_qualified",
            "target_procedure_id": T(A("version", "procedure_id")),
            "target_model_id": T(A("version", "source_model_id")),
            "target_task_id": T(A("version", "source_task_id")),
            "execution_eligible": True, "executable": True,
            "provenance": "held_out_receipt_qualified_simplified_revision"}],
         ["add_edge", "agent", "has_procedure_program_binding", "binding", {}],
         ["add_edge", "binding", "has_target_procedure", "version", {}],
         ["add_node_if_absent", "qualification", "ProcedureBindingQualification", {
            "qualification_id": T(StringConcat(L("qualification:"), binding_id)),
            "status": "revision_held_out_receipts_verified",
            "binding_id": T(binding_id),
            "target_model_id": T(A("version", "source_model_id")),
            "target_contexts": T(A("evaluation", "target_context_pair")),
            "receipt_verified_history_count": T(A("evaluation", "receipt_verified_history_count")),
            "provenance": "simplified_version_held_out_execution"}],
         ["add_edge", "agent", "has_procedure_binding_qualification", "qualification", {}],
         ["add_edge", "binding", "has_binding_qualification", "qualification", {}],
         ["add_edge", "qualification", "qualifies_binding", "binding", {}]],
        batch=False)


def build():
    return {
        "id": SEED_ID, "version": "1.0.0", "depends_on": ["process_schema"],
        "self_load_only": True, "area": OFFLINE_AREA,
        "description": "Retain witnessed parametric process families without treating a template as an executable effect.",
        "microtheory": {"name": SEED_ID,
                         "description": "Lift process structure from explicit source witnesses; verify every instance."},
        "nodes": [{"local_id": 0, "type": "ProcessLiftingPolicy", "attrs": {
            "name": "core_process_lifting_policy", "enabled": 0.0,
            "max_sources": 8.0, "max_bindings": 64.0, "unseen_size_enabled": 0.0,
            "source_assisted_target_qualification_enabled": 0.0,
            "require_shared_capability_invariant_for_transfer": 1.0,
            "max_size": 16.0,
            "max_segment_length": 8.0,
            "max_segment_search_windows": 16.0,
            "branch_transfer_enabled": 0.0,
            "independent_branch_qualification_enabled": 0.0,
            "require_induced_effect_evidence_for_transfer": 0.0,
            "require_measured_action_profiles_for_transfer": 0.0,
            "require_authority_scope_for_transfer": 0.0,
            "require_relational_information_accounting": 0.0,
            "evidence_derived_call_binding_selection_enabled": 0.0,
        }}],
        "edges": [{"src": {"role": "agent_root"}, "type": "has_process_lifting_policy",
                   "tgt": {"local": 0}, "attrs": {}}],
        "productions": productions(SEED_ID, [
            ("Agent", "has_process_lifting_policy", "ProcessLiftingPolicy"),
            ("Agent", "has_lifted_process_family", "LiftedProcessFamily"),
            ("LiftedProcessFamily", "has_source_schema", "ProcessSchema"),
            ("LiftedProcessFamily", "has_lifted_instance", "ProcessSchema"),
            ("ProcessSchema", "lifted_from_family", "LiftedProcessFamily"),
            ("Agent", "has_procedure_definition", "ProcedureDefinition"),
            ("ProcedureDefinition", "implements_capability_invariant", "CapabilityInvariant"),
            ("ProcedureDefinition", "derived_from_capability_outcome", "CapabilityOutcome"),
            ("ProcedureDefinition", "has_procedure_step", "ProcedureStep"),
            ("ProcedureDefinition", "has_recovery_branch_step", "ProcedureStep"),
            ("ProcedureDefinition", "has_recovery_branch_step", "ProcedureStep"),
            ("ProcedureStep", "has_authority_scope", "ControlAuthorityScope"),
            ("CapabilityOutcome", "preserves_capability_invariant", "CapabilityInvariant"),
            ("Agent", "has_procedure_program_family", "ProcedureProgramFamily"),
            ("Agent", "has_procedure_segment_candidate", "ProcedureSegmentCandidate"),
            ("ProcedureSegmentCandidate", "has_source_procedure", "ProcedureDefinition"),
            ("Agent", "has_procedure_profile_segment_candidate", "ProcedureProfileSegmentCandidate"),
            ("ProcedureProfileSegmentCandidate", "has_source_procedure", "ProcedureDefinition"),
            ("ProcedureProgramFamily", "has_source_procedure", "ProcedureDefinition"),
            ("ProcedureProgramFamily", "witnesses_capability_invariant", "CapabilityInvariant"),
            ("Agent", "has_procedure_program_binding", "ProcedureProgramBinding"),
            ("ProcedureProgramBinding", "binds_procedure_family", "ProcedureProgramFamily"),
            ("ProcedureProgramBinding", "has_target_procedure", "ProcedureDefinition"),
            ("ProcedureProgramBinding", "inherits_parent_path_binding", "ProcedureProgramBinding"),
            ("Agent", "has_procedure_binding_qualification", "ProcedureBindingQualification"),
            ("ProcedureProgramBinding", "has_binding_qualification", "ProcedureBindingQualification"),
            ("ProcedureBindingQualification", "qualifies_binding", "ProcedureProgramBinding"),
            ("ProcedureBindingQualification", "inherits_parent_qualification", "ProcedureBindingQualification"),
            ("Agent", "has_procedure_call_request", "ProcedureCallRequest"),
            ("Agent", "has_verified_procedure_action", "ActionRequest"),
            ("Agent", "has_process_induction_hypothesis", "ProcessInductionHypothesis"),
            ("ProcessInductionHypothesis", "supported_by_transition", "TransitionObservation"),
            ("TransitionObservation", "sourced_from_procedure_action", "ActionRequest"),
            ("TransitionObservation", "sourced_from_planner_action", "ActionRequest"),
            ("TransitionObservation", "observed_in_plan_revision", "SystemTwoDecisionRevision"),
            ("SystemTwoDecisionRevision", "has_action_request", "ActionRequest"),
            ("ProcedureStep", "supported_by_transition_hypothesis", "ProcessInductionHypothesis"),
            ("ProcedureStep", "has_induced_transition_evidence", "TransitionObservation"),
            ("ProcedureCallRequest", "calls_through_binding", "ProcedureProgramBinding"),
            ("ProcedureCallRequest", "recovers_failed_call", "ProcedureCallRequest"),
            ("Agent", "has_procedure_failure_report", "ProcedureFailureReport"),
            ("ProcedureFailureReport", "reports_failed_call", "ProcedureCallRequest"),
            ("ProcedureFailureReport", "reports_failed_invocation", "ProcedureExecutionInvocation"),
            ("ProcedureFailureReport", "reports_failed_procedure", "ProcedureDefinition"),
            ("ProcedureFailureReport", "reports_failure_action", "ActionRequest"),
            ("ProcedureFailureReport", "has_failure_observation", "ProcedureActionObservation"),
            ("ProcedureCallRequest", "has_procedure_execution", "ProcedureExecutionInvocation"),
            ("ProcedureCallRequest", "has_action_request", "ActionRequest"),
            ("ProcedureExecutionInvocation", "uses_procedure_binding", "ProcedureProgramBinding"),
            ("ProcedureExecutionInvocation", "executes_target_procedure", "ProcedureDefinition"),
            ("ProcedureExecutionInvocation", "has_pending_action", "ActionRequest"),
            ("ActionRequest", "has_procedure_execution", "ProcedureExecutionInvocation"),
            ("ActionRequest", "has_action_authorization", "ActionAuthorization"),
            ("ActionRequest", "has_authority_scope", "ControlAuthorityScope"),
            ("ActionRequest", "has_procedure_action_observation", "ProcedureActionObservation"),
            ("ActionRequest", "has_action_profile_observation", "ProcedureActionProfileObservation"),
            ("ActionRequest", "has_parent_action_receipt", "ProcedureActionObservation"),
            ("Agent", "has_reflex", "Reflex"),
            ("Agent", "has_action_request", "ActionRequest"),
            ("Agent", "has_procedure_revision_proposal", "ProcedureRevisionProposal"),
            ("Agent", "has_procedure_ablation_evidence", "ProcedureAblationEvidence"),
            ("ProcedureAblationEvidence", "has_terminal_action_request", "ActionRequest"),
            ("ProcedureAblationEvidence", "has_ablation_action", "ActionRequest"),
            ("ProcedureRevisionProposal", "revises_procedure_binding", "ProcedureProgramBinding"),
            ("ProcedureRevisionProposal", "revises_target_procedure", "ProcedureDefinition"),
            ("ProcedureRevisionProposal", "motivated_by_action_receipt", "ActionRequest"),
            ("ProcedureRevisionProposal", "motivated_by_failure_report", "ProcedureFailureReport"),
            ("ProcedureRevisionProposal", "has_revision_evaluation", "ProcedureRevisionEvaluation"),
            ("ProcedureDefinition", "has_revision_evaluation", "ProcedureRevisionEvaluation"),
            ("ProcedureRevisionProposal", "has_recovery_plan_request", "CognitionPlanRequest"),
            ("ProcedureRevisionProposal", "has_recovery_plan_candidate", "ImaginedPlanCandidate"),
            ("CognitionPlanRequest", "has_start_state", "CognitionPlanState"),
            ("CognitionPlanRequest", "has_goal_state", "CognitionPlanState"),
            ("CognitionPlanRequest", "has_imagined_plan_candidate", "ImaginedPlanCandidate"),
            ("ProcedureRevisionProposal", "produced_revision", "ProcedureDefinition"),
            ("ProcedureDefinition", "revises_procedure", "ProcedureDefinition"),
            ("ProcedureDefinition", "composes_recovery_from", "ProcedureDefinition"),
            ("ProcedureStep", "inherited_from_parent_step", "ProcedureStep"),
            ("ProcedureStep", "derived_from_action_request", "ActionRequest"),
            ("ProcedureStep", "has_action_profile_observation", "ProcedureActionProfileObservation"),
            ("ActionRequest", "has_action_authorization", "ActionAuthorization"),
            ("ActionRequest", "has_action_observation", "ImaginedActionObservation"),
            ("ProcedureRevisionEvaluation", "has_revision_step_evidence", "ProcedureRevisionStepEvidence"),
            ("ProcedureRevisionEvaluation", "has_relational_consequence_evidence", "ProcedureRelationalConsequenceEvidence"),
            ("ProcedureRelationalConsequenceEvidence", "has_parent_action_request", "ActionRequest"),
            ("ProcedureRelationalConsequenceEvidence", "has_candidate_action_request", "ActionRequest"),
            ("ProcedureRevisionStepEvidence", "has_step_action_request", "ActionRequest"),
            ("ProcedureStep", "has_revision_step_evidence", "ProcedureRevisionStepEvidence"),
            ("ProcedureDefinition", "has_recovery_branch_step", "ProcedureStep"),
            ("ProcedureDefinition", "has_branch_evidence", "ProcedureRevisionStepEvidence"),
            ("Agent", "has_procedure_branch_program_family", "ProcedureBranchProgramFamily"),
            ("ProcedureBranchProgramFamily", "has_source_procedure", "ProcedureDefinition"),
            ("ProcedureBranchProgramFamily", "witnesses_capability_invariant", "CapabilityInvariant"),
            ("Agent", "has_procedure_branch_program_binding", "ProcedureBranchProgramBinding"),
            ("ProcedureBranchProgramBinding", "qualifies_branch_family", "ProcedureBranchProgramFamily"),
            ("ProcedureBranchProgramBinding", "has_target_procedure", "ProcedureDefinition"),
            ("ProcedureBranchProgramBinding", "qualifies_recovery_branch_step", "ProcedureStep"),
        ]),
        "rules": [source_family_rule(), target_instance_rule(), procedure_family_rule(),
                  materialize_measured_procedure_step_profile_rule(),
                  materialize_measured_profile_role_program_rule(),
                  retain_family_capability_invariant_evidence_rule(),
                  procedure_segment_candidate_rule(),
                  procedure_segment_candidate_rule("generalized"),
                  procedure_segment_candidate_rule(segment_length=3),
                  procedure_segment_candidate_rule("generalized", segment_length=3),
                  procedure_segment_candidate_rule(segment_length=4),
                  procedure_segment_candidate_rule("generalized", segment_length=4),
                  procedure_segment_candidate_rule(segment_length=5),
                  procedure_segment_candidate_rule("generalized", segment_length=5),
                  procedure_segment_candidate_rule(segment_length=6),
                  procedure_segment_candidate_rule("generalized", segment_length=6),
                  procedure_segment_candidate_rule(segment_length=7),
                  procedure_segment_candidate_rule("generalized", segment_length=7),
                  procedure_segment_candidate_rule(segment_length=8),
                  procedure_segment_candidate_rule("generalized", segment_length=8),
                  procedure_family_from_unique_segment_rule(),
                  procedure_family_from_unique_segment_rule("generalized"),
                  procedure_target_alignment_rule(), procedure_target_qualification_rule(),
                  qualify_local_procedure_from_independent_histories_rule(),
                  materialize_target_role_program_from_receipts_rule(),
                  materialize_step_authority_scope_from_receipt_rule(),
                  materialize_branch_authority_scope_from_receipt_rule(),
                  bind_scope_to_selected_main_action_rule(),
                  bind_scope_to_selected_branch_action_rule(),
                  bind_scope_to_selected_main_action_rule(),
                  bind_scope_to_selected_branch_action_rule(),
                  procedure_target_qualification_from_family_rule(),
                  inherit_qualified_parent_path_to_expansion_revision_rule(),
                  materialize_retrieval_signature_for_qualified_binding_rule(),
                  retrieve_unique_procedure_binding_for_call_rule(),
                  abstain_ambiguous_procedure_binding_for_call_rule(),
                  abstain_missing_procedure_retrieval_key_rule(),
                  abstain_no_eligible_procedure_binding_for_call_rule(),
                  abstain_goal_mismatch_for_retrieved_procedure_binding_rule(),
                  initialize_bound_procedure_call_rule(),
                  abstain_bound_procedure_call_without_unique_reflex_rule(),
                  abstain_bound_procedure_call_on_state_binding_mismatch_rule(),
                  advance_bound_procedure_call_rule(),
                  halt_bound_procedure_before_unresolved_successor_rule(),
                  issue_guarded_recovery_branch_rule(),
                  continue_guarded_recovery_branch_rule(),
                  resume_parent_after_guarded_recovery_branch_rule(),
                  revoke_branch_binding_on_verified_branch_failure_rule(),
                  complete_bound_procedure_call_rule(),
                  retain_state_preserving_simplification_failure_for_parent_fallback_rule(),
                  halt_failed_bound_procedure_rule(),
                  reject_call_through_revoked_binding_rule(),
                  cancel_unreleased_sibling_call_after_revocation_rule(),
                  halt_bound_procedure_on_duplicate_receipt_evidence_rule(),
                  retry_parent_after_verified_no_change_revision_failure_rule(),
                  propose_procedure_expansion_from_repeated_counterexamples_rule(),
                  propose_procedure_expansion_across_revoked_bindings_rule(),
                  attach_planner_candidate_to_expansion_proposal_rule(),
                  propose_procedure_simplification_from_receipt_verified_ablations_rule(),
                  materialize_simplification_candidate_rule(),
                  promote_simplification_after_held_out_receipt_evaluation_rule(),
                  verify_relational_consequence_evidence_rule(),
                  summarize_relational_consequence_evidence_rule(),
                  ground_rebased_simplified_first_step_rule(),
                  materialize_planned_expansion_candidate_rule(),
                  materialize_expanded_simplified_candidate_rule(),
                  promote_expansion_after_held_out_receipt_evaluation_rule(),
                  ground_expanded_recovery_step_rule(),
                  qualify_target_revision_as_source_witness_rule(),
                  qualify_simplified_target_revision_as_source_witness_rule(),
                  ground_simplified_recovery_step_rule(),
                  inherit_source_revision_capability_evidence_rule(),
                  procedure_branch_family_rule(),
                  retain_branch_family_capability_invariant_evidence_rule(),
                  materialize_target_branch_step_from_receipt_rule(),
                  materialize_source_branch_step_from_receipts_rule(),
                  materialize_source_branch_step_from_receipts_rule(simplified=True),
                  align_target_to_branch_family_rule(),
                  qualify_local_branch_from_independent_histories_rule(),
                  retain_expanded_main_path_receipts_rule(),
                  retain_expanded_main_path_receipts_rule(imagined_observation=True),
                  retain_steps_on_qualified_expansion_path_rule(),
                  retain_unchanged_simplified_step_lineage_rule(),
                  retain_unchanged_simplified_step_lineage_rule(imagined_observation=True),
                  qualify_simplified_version_for_recall_rule(),
                  link_induced_planner_effect_to_procedure_step_rule(),
                  attach_matching_induction_support_to_step_rule(),
                  materialize_induced_role_program_rule(),
                  invalidate_family_on_disputed_induced_effect_rule(),
                  revoke_binding_to_disputed_effect_family_rule(),
                  link_induced_effect_to_procedure_step_rule(),
                  link_induced_effect_to_procedure_step_rule(branch=True)],
    }


def main():
    OUT.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
