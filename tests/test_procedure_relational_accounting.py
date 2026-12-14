"""Relational consequences stay auditable apart from decision weights."""
import pytest

from evaluation.process_mastery.harness import Agent


def _agent():
    return Agent(
        extra_seeds=("process_lifting",),
        policy_overrides={
            "ProcessLiftingPolicy": {
                "require_relational_information_accounting": 1.0,
            },
            "InventionPolicy": {"enabled": 0.0},
        },
    )


def _paired_action(agent, context_id, role, state, receipt, *,
                   relational_fact_signature, relational_consequence_signature,
                   corrupt_observation=False):
    request_id = f"{role}:{context_id}"
    action = agent.s.add_node("ActionRequest", {
        "request_id": request_id, "task_context_id": context_id,
        "status": "emitted", "action_key": "collect_last_unit",
        "sink_route": f"native:{role}:collect_last_unit",
        "source_epoch": 20.0, "sink_receipt_id": receipt,
        "planner_relational_projection_trace": [[
            relational_fact_signature, relational_consequence_signature,
        ]],
    })
    authorization = agent.s.add_node("ActionAuthorization", {
        "request_id": request_id, "status": "consumed",
        "action_key": "collect_last_unit",
        "sink_route": f"native:{role}:collect_last_unit",
        "source_epoch": 20.0,
    })
    observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": request_id,
        "sink_receipt_id": "mismatched-observation-receipt" if corrupt_observation else receipt,
        "source_epoch": 20.0,
        "observed_state_key": state,
        "relational_fact_signature": relational_fact_signature,
        "relational_consequence_signature": relational_consequence_signature,
    })
    profile = agent.s.add_node("ProcedureActionProfileObservation", {
        "status": "verified", "evidence_origin": "native_sink_measurement",
        "action_request_id": request_id, "sink_receipt_id": receipt,
        "source_epoch": 20.0, "observed_state_key": state,
        "observed_relational_fact_signature": relational_fact_signature,
        "observed_relational_consequence_signature": relational_consequence_signature,
    })
    agent.s.add_edge(action, "has_action_authorization", authorization, {})
    agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
    agent.s.add_edge(action, "has_action_profile_observation", profile, {})
    return action


def _record(agent, evaluation, index, *, dependent, weight_signature,
            corrupt_receipt=False, incomplete=False,
            corrupt_relational_observation=False,
            candidate_erases_relation=False,
            relational_comparison_status="preserved"):
    context = f"ria-context-{index}"
    relation_signature = ("last-unit", "other-party-depends") if dependent else (
        "last-unit", "no-other-party-dependency")
    lost = ["other-party-access-to-resource"] if dependent else []
    effect = ("learner-acquires-last-unit", "other-party-loses-access") if dependent else (
        "learner-acquires-last-unit", "no-other-party-access-loss")
    parent_receipt = f"parent-receipt-{index}"
    candidate_receipt = f"candidate-receipt-{index}"
    parent_action = _paired_action(
        agent, context, "parent", f"collected:{index}",
        parent_receipt, relational_fact_signature=relation_signature,
        relational_consequence_signature=effect,
        corrupt_observation=corrupt_receipt)
    candidate_effect = (effect if relational_comparison_status == "preserved" and
                        not candidate_erases_relation else
                        ("learner-acquires-last-unit", "participant-consequence-erased"))
    candidate_action = _paired_action(
        agent, context, "candidate", f"collected:{index}", candidate_receipt,
        relational_fact_signature=(
            ("forged-relation",) if corrupt_relational_observation
            else relation_signature),
        relational_consequence_signature=candidate_effect)
    evidence = agent.s.add_node("ProcedureRelationalConsequenceEvidence", {
        "evidence_id": f"ria-evidence-{index}",
        "status": "pending", "evidence_origin": "native_g3_relational_observation",
        "relational_comparison_status": relational_comparison_status,
        "target_context_id": context,
        "target_context_index": index,
        "relational_fact_signature": relation_signature,
        "affected_party_ids": ["participant-b"] if dependent else [],
        "per_party_option_changes": ([{
            "party_id": "participant-b", "before": ["use-last-unit"], "after": [],
        }] if dependent else []),
        "lost_reachable_options": lost,
        "gained_reachable_options": ["learner-access-to-resource"],
        "resource_burdens": ["last-accessible-unit-consumed"],
        "effects_along_way": ["collect-resource", *effect],
        "feasible_repairs": [] if not dependent else ["restore-unit-before-use"],
        "unknowns": [],
        "learner_continuity_signature": "prior-skills-and-open-goals-retained",
        "replacement_or_rollback_effects": [
            "retain-parent-definition", "record-intervening-state-change",
        ],
        "parent_consequence_signature": effect,
        "candidate_consequence_signature": candidate_effect,
        "parent_observed_consequence_signature": effect,
        "candidate_observed_consequence_signature": candidate_effect,
        "parent_planner_relational_projection_trace": [[relation_signature, effect]],
        "candidate_planner_relational_projection_trace": [
            [relation_signature, candidate_effect]],
        "parent_observed_state_key": f"collected:{index}",
        "candidate_observed_state_key": f"collected:{index}",
        "decision_weight_signature": weight_signature,
    })
    agent.s.add_edge(evaluation, "has_relational_consequence_evidence", evidence, {})
    agent.s.add_edge(evidence, "has_parent_action_request", parent_action, {})
    agent.s.add_edge(evidence, "has_candidate_action_request", candidate_action, {})
    return evidence


@pytest.mark.parametrize(
    "control", ["missing_repair", "missing_continuity", "receipt_mismatch",
                "missing_context", "unresolved_relation",
                "relational_observation_mismatch", "consequence_mismatch"])
def test_relational_revision_evidence_requires_receipts_and_separate_weight_record(control):
    agent = _agent()
    proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "ria-proposal", "revision_kind": "simplify_remove_step",
        "status": "unassessed_ablation_candidate",
    })
    evaluation = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "ria-evaluation", "status": "held_out_evaluation_passed",
        "held_out_case_count": 3,
        "target_context_pair": ("ria-context-0", "ria-context-1", "ria-context-2"),
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", proposal, {})
    agent.s.add_edge(proposal, "has_revision_evaluation", evaluation, {})

    records = []
    for index, (dependent, weight) in enumerate((
            (False, "weights-a"), (True, "weights-a"), (True, "weights-b"))):
        record = _record(
            agent, evaluation, index, dependent=dependent,
            weight_signature=weight,
            corrupt_receipt=(control == "receipt_mismatch" and index == 1),
            corrupt_relational_observation=(
                control == "relational_observation_mismatch" and index == 1),
            candidate_erases_relation=(control == "consequence_mismatch" and index == 1),
            relational_comparison_status=(
                "counterexample" if control == "unresolved_relation" and index == 1
                else "preserved"),
        )
        if control == "missing_repair" and index == 1:
            agent.s.set_attr(record, "feasible_repairs", None)
        if control == "missing_continuity" and index == 1:
            agent.s.set_attr(record, "learner_continuity_signature", None)
        if control == "missing_context" and index == 2:
            agent.s.set_attr(record, "target_context_id", "ria-context-1")
        records.append(record)

    for _ in range(4):
        agent.s.tick(1000)

    assert agent.attrs(evaluation).get("relational_accounting_status") != "verified_complete"
    if control in {"missing_repair", "missing_continuity", "receipt_mismatch",
                   "relational_observation_mismatch"}:
        assert agent.attrs(records[1])["status"] == "pending", agent.attrs(records[1])
    if control == "unresolved_relation":
        assert agent.attrs(records[1])["status"] == "relational_evidence_verified"
        assert agent.attrs(records[1])["relational_comparison_status"] == "counterexample"
    if control == "consequence_mismatch":
        assert agent.attrs(records[1])["status"] == "relational_evidence_verified"
        assert agent.attrs(records[1])["relational_comparison_status"] == "preserved"
        assert agent.attrs(records[1])["parent_consequence_signature"] != \
            agent.attrs(records[1])["candidate_consequence_signature"]


def test_relational_consequences_change_with_relation_not_with_decision_weights():
    agent = _agent()
    proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "ria-positive-proposal", "revision_kind": "simplify_remove_step",
        "status": "unassessed_ablation_candidate",
    })
    evaluation = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "ria-positive-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 3,
        "target_context_pair": ("ria-context-0", "ria-context-1", "ria-context-2"),
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", proposal, {})
    agent.s.add_edge(proposal, "has_revision_evaluation", evaluation, {})

    records = [
        _record(agent, evaluation, 0, dependent=False, weight_signature="weights-a"),
        _record(agent, evaluation, 1, dependent=True, weight_signature="weights-a"),
        _record(agent, evaluation, 2, dependent=True, weight_signature="weights-b"),
    ]
    for _ in range(4):
        agent.s.tick(1000)

    attrs = [agent.attrs(record) for record in records]
    assert attrs[0]["relational_fact_signature"] != attrs[1]["relational_fact_signature"]
    assert attrs[1]["decision_weight_signature"] == attrs[0]["decision_weight_signature"]
    assert attrs[1]["parent_consequence_signature"] != attrs[0]["parent_consequence_signature"]
    assert attrs[1]["decision_weight_signature"] != attrs[2]["decision_weight_signature"]
    assert attrs[1]["relational_fact_signature"] == attrs[2]["relational_fact_signature"]
    assert attrs[1]["parent_consequence_signature"] == attrs[2]["parent_consequence_signature"]
    assert all(row["status"] == "relational_evidence_verified" for row in attrs)
    assert agent.attrs(evaluation)["relational_accounting_status"] == "verified_complete"
