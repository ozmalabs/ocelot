"""P10.02 witnessed process-family lifting and native instance checks."""
import pytest

from evaluation.process_mastery.harness import Agent


def _family_agent():
    return Agent(extra_seeds=("process_lifting",),
                 policy_overrides={"ProcessLiftingPolicy": {"enabled": 1.0},
                                   "InventionPolicy": {"enabled": 0.0}})


def _cycle(n):
    return [(i + 1) % n for i in range(n)]


def _swap(n):
    p = list(range(n))
    p[0], p[1] = p[1], p[0]
    return p


def _compose(a, b):
    return [b[a[i]] for i in range(len(a))]


def _inverse(p):
    out = [0] * len(p)
    for i, j in enumerate(p):
        out[j] = i
    return out


def _commutator(n):
    a, b = _cycle(n), _swap(n)
    return _compose(_compose(_compose(a, b), _inverse(a)), _inverse(b))


def _pair(agent, right_kind="permutation"):
    agent.add_domain("train-3", "permutation", [[0, 1, 2]], {"c0": _commutator(3)}, size=3)
    agent.add_domain("train-5", right_kind, [[0, 1, 2, 3, 4]], {"c1": _commutator(5)}, size=5)
    for domain, size in (("train-3", 3), ("train-5", 5)):
        schema = agent.schemas(domain)[0]
        agent.s.set_attr(schema, "operator", "commutator")
        agent.s.set_attr(schema, "expr_tree", [
            "commutator", ["cycle", size, 0, size], ["swap", size, 0, 1]])
    for _ in range(5):
        agent.s.tick(1000)


def test_parameterized_commutator_lifts():
    agent = _family_agent()
    _pair(agent)
    families = agent.nodes("LiftedProcessFamily")
    assert len(families) == 1, [agent.attrs(family) for family in families]
    attrs = agent.attrs(families[0])
    assert attrs["status"] == "witnessed_candidate"
    assert attrs["witness_count"] == 2
    assert attrs["effect_evaluation"] == "unverified_template"
    assert attrs["template"][0] == ("commutator", ("cycle", ("·?·",), 0, ("·?·",)),
                                     ("swap", ("·?·",), 0, 1))


def test_unseen_size_verified():
    agent = _family_agent()
    _pair(agent)
    agent.s.set_attr(agent.nodes("ProcessLiftingPolicy")[0], "unseen_size_enabled", 1.0)
    agent.add_domain("test-6", "permutation", [[0, 1, 2, 3, 4, 5]],
                     {"identity": list(range(6))}, size=6)
    for _ in range(5):
        agent.s.tick(1000)
    lifted = [s for s in agent.schemas("test-6")
              if agent.attrs(s).get("provenance") == "lifted_from_witness"]
    assert len(lifted) == 1
    attrs = agent.attrs(lifted[0])
    assert list(attrs["params"]) == _commutator(6)
    assert attrs["effect_evaluation"] == "exact:native_lift_on_target_probes"
    assert attrs["verification_receipt"] == "native_target_domain_fingerprint"
    assert len(attrs["params"]) == 6


def test_mismatched_kind_rejected():
    agent = _family_agent()
    _pair(agent, right_kind="integer_matrix")
    assert not agent.nodes("LiftedProcessFamily")


def test_bad_binding_rejected():
    agent = _family_agent()
    _pair(agent)
    agent.s.set_attr(agent.nodes("ProcessLiftingPolicy")[0], "unseen_size_enabled", 1.0)
    family = agent.nodes("LiftedProcessFamily")[0]
    witness = list(agent.attrs(family)["template"])
    sigmas = list(witness[1])
    first = dict(sigmas[0])
    first[(1, 3)] = 2
    sigmas[0] = first
    agent.s.set_attr(family, "template", (witness[0], tuple(sigmas)))
    agent.add_domain("bad-6", "permutation", [[0, 1, 2, 3, 4, 5]],
                     {"identity": list(range(6))}, size=6)
    for _ in range(5):
        agent.s.tick(1000)
    assert not [s for s in agent.schemas("bad-6")
                if agent.attrs(s).get("provenance") == "lifted_from_witness"]


def test_lifted_provenance_retained():
    agent = _family_agent()
    _pair(agent)
    family = agent.nodes("LiftedProcessFamily")[0]
    parents = agent.s.neighbours(family, "has_source_schema")
    assert len(parents) == 2
    assert agent.attrs(family)["provenance"] == "anti_unify_witness"
    assert len(set(agent.attrs(family)["source_domains"])) == 2


def _procedure_family_agent(max_segment_search_windows=None, max_segment_length=None):
    lifting_policy = {"enabled": 1.0}
    if max_segment_search_windows is not None:
        lifting_policy["max_segment_search_windows"] = float(max_segment_search_windows)
    if max_segment_length is not None:
        lifting_policy["max_segment_length"] = float(max_segment_length)
    return Agent(extra_seeds=("imagined_candidate_arbitration", "process_lifting"),
                 policy_overrides={"ProcessLiftingPolicy": lifting_policy,
                                   "ImaginedArbitrationPolicy": {"enabled": 0.0},
                                   "InventionPolicy": {"enabled": 0.0}})


def test_receipt_induced_effect_links_only_to_its_matching_procedure_step():
    agent = Agent(extra_seeds=("process_induction", "process_lifting"),
                  policy_overrides={
                      "ProcessLiftingPolicy": {"enabled": 1.0},
                      "ModelLearningPolicy": {"enabled": 1.0},
                      "InventionPolicy": {"enabled": 0.0}})
    target = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "role-transfer", "version_id": "role-transfer:v1",
        "owner_id": "owner-a", "source_model_id": "model-a",
        "model_epoch": 2, "frame_epoch": 5})
    agent.s.add_edge(agent.ag, "has_procedure_definition", target, {})
    step = agent.s.add_node("ProcedureStep", {
        "step_index": 0, "operation_key": "fill_role",
        "precondition_state_key": "empty", "expected_state_key": "full",
        "source_request_id": "evt-1", "source_receipt_id": "receipt-1"})
    agent.s.add_edge(target, "has_procedure_step", step, {})
    hypothesis = agent.s.add_node("ProcessInductionHypothesis", {
        "owner_id": "owner-a", "action_kind": "fill_role",
        "model_epoch": 2, "frame_epoch": 5, "status": "candidate",
        "support_count": 2})
    agent.s.add_edge(agent.ag, "has_process_induction_hypothesis", hypothesis, {})
    for index in (1, 2):
        revision = agent.s.add_node("SystemTwoDecisionRevision", {
            "request_id": f"task-{index}", "owner_id": "owner-a",
            "model_id": "model-a", "model_epoch": 2, "manifold_epoch": 5})
        action = agent.s.add_node("ActionRequest", {
            "request_id": f"evt-{index}", "status": "emitted",
            "candidate_provenance": "imagined", "action_key": "fill_role",
            "procedure_step_index": 0, "expected_state_key": "full",
            "sink_receipt_id": f"receipt-{index}"})
        agent.s.add_edge(revision, "has_action_request", action, {})
        transition = agent.s.add_node("TransitionObservation", {
            "event_id": f"evt-{index}",
            "action_kind": "fill_role", "before_value": "empty",
            "after_value": "full"})
        agent.s.add_edge(hypothesis, "supported_by_transition", transition, {})
        agent.s.add_edge(transition, "sourced_from_planner_action", action, {})
        agent.s.add_edge(transition, "observed_in_plan_revision", revision, {})
        if index == 1:
            agent.s.add_edge(step, "derived_from_action_request", action, {})
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.s.neighbours(step, "supported_by_transition_hypothesis") == [hypothesis]
    assert len(agent.s.neighbours(step, "has_induced_transition_evidence")) == 2


def _procedure_definition(agent, procedure_id, model_id, task_id, actions,
                         effect_channels=1):
    normalized = []
    for item in actions:
        action, source, effect, unit, *profile = item
        duration = float(profile[0]) if profile else 1.0
        effort = float(profile[1]) if len(profile) > 1 else 1.0
        normalized.append((action, source, effect, unit, duration, effort))
    projection = [[0.0 for _ in range(effect_channels)]]
    widths = [[1.0 for _ in range(effect_channels)]]
    program = [("step", index, action, source, effect, duration, projection, [effort],
                [[0.0]], widths, unit)
               for index, (action, source, effect, unit, duration, effort)
               in enumerate(normalized)]
    role_program = [("step", index, ("action", action), ("input_state", source),
                     ("effect_state", effect),
                     ("operation_profile", ("duration", duration),
                      ("effort", [effort]), ("unit", unit)),
                     ("input_from_previous_receipt", index > 0),
                     ("previous_effect_matches_input",
                      index == 0 or normalized[index - 1][2] == source),
                     ("effect_signature", ("value_channels", effect_channels),
                      ("width_channels", effect_channels)))
                    for index, (action, source, effect, unit, duration, effort)
                    in enumerate(normalized)]
    feedback_verified = all(index == 0 or normalized[index - 1][2] == source
                            for index, (_action, source, _effect, _unit, _duration, _effort)
                            in enumerate(normalized))
    definition = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": procedure_id, "status": "candidate",
        "source_model_id": model_id, "source_task_id": task_id,
        "version_id": f"{procedure_id}:v1",
        "entry_state_key": normalized[0][1], "goal_state_key": normalized[-1][2],
        "evidence_status": "whole_path_receipt_verified",
        "feedback_chain_status": "verified" if feedback_verified else "mismatch",
        "step_count": len(actions), "program_term": program,
        "role_program_term": role_program,
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", definition, {})
    return definition


def _link_verified_source_step(agent, procedure, step, epoch=1.0):
    attrs = agent.attrs(step)
    instruction = agent.attrs(procedure)["program_term"][int(attrs["step_index"]) - 1]
    operation = instruction[2]
    route = f"verified_source_fixture:{operation}"
    request_id, receipt_id = attrs["source_request_id"], attrs["source_receipt_id"]
    agent.s.set_attr(step, "operation_key", operation)
    agent.s.set_attr(step, "source_epoch", float(epoch))
    action = agent.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": request_id, "source_epoch": float(epoch),
        "action_key": operation, "sink_route": route, "sink_receipt_id": receipt_id,
        "expected_state_key": attrs["expected_state_key"],
    })
    authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": request_id, "source_epoch": float(epoch),
        "action_key": operation, "sink_route": route,
    })
    observation = agent.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": request_id,
        "source_epoch": float(epoch), "sink_receipt_id": receipt_id,
        "observed_state_key": attrs["expected_state_key"],
    })
    agent.s.add_edge(step, "derived_from_action_request", action, {})
    agent.s.add_edge(action, "has_action_authorization", authorization, {})
    agent.s.add_edge(action, "has_action_observation", observation, {})


def _run_redundant_preparation_case(program_term, case_id, target_available):
    """Execute the tiny held-out world used by the remove-no-op revision test."""
    state = "start"
    receipts = []
    violations = 0
    for index, step in enumerate(program_term):
        action, precondition, expected = step[2], step[3], step[4]
        if state != precondition:
            violations += 1
            break
        if action == "no_op_prepare":
            observed = state
        elif action == "locate" and target_available and state == "start":
            observed = "done"
        else:
            observed = state
        receipt = f"{case_id}:step:{index}"
        receipts.append(receipt)
        if observed != expected:
            violations += 1
            break
        state = observed
    return {
        "success": state == "done" and violations == 0,
        "goal_state": state,
        "receipts": receipts,
        "all_receipts_verified": bool(receipts) and len(set(receipts)) == len(receipts),
        "constraint_violations": violations,
    }


def test_two_local_receipt_histories_qualify_procedure_without_transfer_family():
    agent = _procedure_family_agent()
    histories = [
        _procedure_definition(
            agent, "local-data-task-a", "data-model", "data-task-a",
            [("read_data", "a-start", "a-read", "joule"),
             ("write_data", "a-read", "a-goal", "joule")]),
        _procedure_definition(
            agent, "local-data-task-b", "data-model", "data-task-b",
            [("read_data", "b-start", "b-read", "joule"),
             ("write_data", "b-read", "b-goal", "joule")]),
    ]
    for history_index, procedure in enumerate(histories):
        for step_index, instruction in enumerate(
                agent.attrs(procedure)["program_term"], start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_id": f"{agent.attrs(procedure)['procedure_id']}:step:{step_index}",
                "step_index": step_index, "binding_status": "source_local_verified",
                "source_request_id": f"local-task-{history_index}-request-{step_index}",
                "source_receipt_id": f"local-task-{history_index}-receipt-{step_index}",
                "source_epoch": float(10 + history_index),
                "operation_key": instruction[2],
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "effect_values": instruction[6],
                "required_effort": instruction[7], "effect_times": instruction[8],
                "effect_widths": instruction[9], "intervention_unit": instruction[10],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step,
                                       epoch=float(10 + history_index))

    for _ in range(5):
        agent.s.tick(1000)

    assert not agent.nodes("ProcedureProgramFamily")
    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("binding_status") ==
                "independently_qualified_local_procedure"]
    assert len(bindings) == 1, {
        "procedures": [agent.attrs(procedure) for procedure in histories],
        "steps": [(agent.attrs(step), agent.attrs(agent.s.neighbours(
            step, "derived_from_action_request")[0]))
                  for procedure in histories
                  for step in agent.s.neighbours(procedure, "has_procedure_step")],
    }
    assert all(agent.attrs(binding)["status"] == "target_qualified"
               and agent.attrs(binding)["execution_eligible"] is True
               and agent.attrs(binding)["executable"] is True
               for binding in bindings)
    qualifications = [agent.s.neighbours(binding, "has_binding_qualification")[0]
                       for binding in bindings]
    assert all(agent.attrs(item)["status"] ==
               "qualified_from_independent_target_histories"
               and agent.attrs(item)["receipt_verified_history_count"] == 2
               for item in qualifications)
    assert all(set(agent.attrs(item)["target_task_pair"]) ==
               {"data-task-a", "data-task-b"} for item in qualifications)

    negative = _procedure_family_agent()
    unverified = [
        _procedure_definition(
            negative, "local-unverified-task-a", "unverified-data-model",
            "unverified-task-a",
            [("read_data", "a-start", "a-read", "joule"),
             ("write_data", "a-read", "a-goal", "joule")]),
        _procedure_definition(
            negative, "local-unverified-task-b", "unverified-data-model",
            "unverified-task-b",
            [("read_data", "b-start", "b-read", "joule"),
             ("write_data", "b-read", "b-goal", "joule")]),
    ]
    for history_index, procedure in enumerate(unverified):
        for step_index, instruction in enumerate(
                negative.attrs(procedure)["program_term"], start=1):
            step = negative.s.add_node("ProcedureStep", {
                "step_id": f"unverified-{history_index}:step:{step_index}",
                "step_index": step_index, "binding_status": "source_local_verified",
                "source_request_id": f"unverified-{history_index}-request-{step_index}",
                "source_receipt_id": f"unverified-{history_index}-receipt-{step_index}",
                "source_epoch": float(20 + history_index),
                "operation_key": instruction[2],
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "effect_values": instruction[6],
                "required_effort": instruction[7], "effect_times": instruction[8],
                "effect_widths": instruction[9], "intervention_unit": instruction[10],
            })
            negative.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(negative, procedure, step,
                                       epoch=float(20 + history_index))
    second_step = negative.s.neighbours(unverified[1], "has_procedure_step")[1]
    second_action = negative.s.neighbours(second_step, "derived_from_action_request")[0]
    second_observation = negative.s.neighbours(second_action, "has_action_observation")[0]
    negative.s.set_attr(second_observation, "status", "unverified")
    for _ in range(5):
        negative.s.tick(1000)
    assert not negative.nodes("ProcedureProgramBinding")


def test_parent_and_derived_simplification_do_not_count_as_independent_histories():
    agent = _procedure_family_agent()

    def add_history(procedure, prefix, epoch):
        for index, instruction in enumerate(agent.attrs(procedure)["program_term"], start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_id": f"{prefix}:step:{index}", "step_index": index,
                "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}:request:{index}",
                "source_receipt_id": f"{prefix}:receipt:{index}",
                "source_epoch": float(epoch), "operation_key": instruction[2],
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "effect_values": instruction[6],
                "required_effort": instruction[7], "effect_times": instruction[8],
                "effect_widths": instruction[9], "intervention_unit": instruction[10],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step, epoch=float(epoch))

    programs = {
        "parent-a": [("prepare", "start", "ready", "unit"),
                     ("inspect", "ready", "middle", "unit"),
                     ("report", "middle", "goal", "unit")],
        "parent-b": [("prepare", "start", "ready", "unit"),
                     ("inspect", "ready", "middle", "unit"),
                     ("report", "middle", "goal", "unit")],
    }
    parents = {}
    revisions = {}
    for index, (task, program) in enumerate(programs.items()):
        parent = _procedure_definition(
            agent, task, "lineage-model", task, program)
        parents[task] = parent
        shortened = _procedure_definition(
            agent, f"{task}-short", "lineage-model", f"{task}-short",
            program[1:])
        agent.s.set_attr(shortened, "revision_kind", "simplify_remove_step")
        agent.s.set_attr(shortened, "evidence_status",
                         "revision_held_out_receipts_verified")
        agent.s.set_attr(shortened, "transfer_partition_role", "target_held_out")
        agent.s.add_edge(shortened, "revises_procedure", parent, {})
        revisions[task] = shortened
        add_history(parent, task, 40 + index)
        add_history(shortened, f"{task}-short", 50 + index)

    for _ in range(6):
        agent.s.tick(1000)

    local = [binding for binding in agent.nodes("ProcedureProgramBinding")
             if agent.attrs(binding).get("binding_status") ==
             "independently_qualified_local_procedure"]
    revision_ids = {agent.attrs(revision)["procedure_id"]
                    for revision in revisions.values()}
    parent_ids = {agent.attrs(parent)["procedure_id"] for parent in parents.values()}
    revision_bindings = [binding for binding in local
                         if agent.attrs(binding).get("target_procedure_id") in revision_ids]
    assert revision_bindings
    for binding in revision_bindings:
        qualification = agent.s.neighbours(binding, "has_binding_qualification")[0]
        procedure_pair = set(agent.attrs(qualification)["target_procedure_pair"])
        assert procedure_pair <= revision_ids
        assert not procedure_pair & parent_ids


def test_receipt_verified_procedures_form_inactive_cross_model_family():
    agent = _procedure_family_agent()
    _procedure_definition(agent, "spatial-bracket", "spatial-model", "spatial-task",
                         [("probe_space", "space-start", "space-left", "joule"),
                          ("probe_space", "space-left", "reach_target", "joule")])
    _procedure_definition(agent, "record-bracket", "records-model", "records-task",
                         [("read_record", "records-start", "records-lower", "joule"),
                          ("read_record", "records-lower", "find_record", "joule")])

    for _ in range(4):
        agent.s.tick(1000)

    families = agent.nodes("ProcedureProgramFamily")
    assert len(families) == 1, [agent.attrs(family) for family in families]
    attrs = agent.attrs(families[0])
    assert attrs["status"] == "witnessed_candidate"
    assert attrs["witness_count"] == 2
    assert attrs["executable"] is False
    assert attrs["target_verification_required"] is True
    assert attrs["provenance"] == "receipt_backed_procedure_anti_unification"
    template = attrs["program_template"]
    assert [step[:2] for step in template] == [("step", 0), ("step", 1)]
    assert template[0][2:5] == (("action", ("·?·",)), ("input_state", "external_entry"),
                                ("effect_state", ("·?·",)))
    assert template[-1][4] == ("effect_state", "external_exit")
    assert [step[6][1] for step in template] == [False, True]
    assert [step[7][1] for step in template] == [True, True]
    assert len(attrs["source_residuals"]) == 2
    assert len(agent.s.neighbours(families[0], "has_source_procedure")) == 2
    assert attrs["program_template"] != agent.attrs(agent.s.neighbours(
        families[0], "has_source_procedure")[0])["program_term"]


def test_transfer_can_require_sink_measured_profiles_for_source_and_target_roles():
    def run_target_profile(target_profile=None, authority_scope_mode="off"):
        agent = _procedure_family_agent()
        policy = agent.nodes("ProcessLiftingPolicy")[0]
        agent.s.set_attr(policy, "source_assisted_target_qualification_enabled", 1.0)
        agent.s.set_attr(policy, "require_shared_capability_invariant_for_transfer", 0.0)
        agent.s.set_attr(policy, "require_measured_action_profiles_for_transfer", 1.0)
        agent.s.set_attr(policy, "require_authority_scope_for_transfer",
                         1.0 if authority_scope_mode != "off" else 0.0)

        programs = [
            ("source-a", "model-a", "task-a", [
                ("load_a", "a-entry", "a-middle", "joule", 90.0, 9.0),
                ("save_a", "a-middle", "a-goal", "joule", 90.0, 9.0),
            ], ((2.0, 1.0), (4.0, 2.0))),
            ("source-b", "model-b", "task-b", [
                ("prep_b", "b-start", "b-entry", "joule", 90.0, 9.0),
                ("read_b", "b-entry", "b-middle", "joule", 90.0, 9.0),
                ("close_b", "b-middle", "b-goal", "joule", 90.0, 9.0),
            ], ((1.0, 0.5), (2.0, 1.0), (4.0, 2.0))),
            ("target", "model-target", "task-target", [
                ("prep_target", "t-start", "t-entry", "joule", 90.0, 9.0),
                ("read_target", "t-entry", "t-middle", "joule", 90.0, 9.0),
                ("close_target", "t-middle", "t-goal", "joule", 90.0, 9.0),
            ], target_profile),
        ]

        definitions = []
        for history_index, (procedure_id, model_id, task_id, operations, measured) in enumerate(
                programs):
            procedure = _procedure_definition(
                agent, procedure_id, model_id, task_id, operations)
            definitions.append(procedure)
            if measured is None:
                continue
            for step_index, (instruction, profile) in enumerate(zip(
                    agent.attrs(procedure)["program_term"], measured), start=1):
                step = agent.s.add_node("ProcedureStep", {
                    "step_id": f"{procedure_id}:measured-step:{step_index}",
                    "step_index": step_index, "binding_status": "source_local_verified",
                    "source_request_id": f"{procedure_id}:request:{step_index}",
                    "source_receipt_id": f"{procedure_id}:receipt:{step_index}",
                    "source_epoch": float(20 + history_index),
                    "operation_key": instruction[2],
                    "precondition_state_key": instruction[3],
                    "expected_state_key": instruction[4],
                    "effect_duration": instruction[5], "effect_values": instruction[6],
                    "required_effort": instruction[7], "effect_times": instruction[8],
                    "effect_widths": instruction[9], "intervention_unit": instruction[10],
                })
                agent.s.add_edge(procedure, "has_procedure_step", step, {})
                _link_verified_source_step(
                    agent, procedure, step, epoch=float(20 + history_index))
                action = agent.s.neighbours(step, "derived_from_action_request")[0]
                action_attrs = agent.attrs(action)
                if model_id == "model-target" and authority_scope_mode != "off":
                    scope_token = f"target-local:{instruction[2]}"
                    if not (authority_scope_mode == "missing" and step_index == 2):
                        agent.s.set_attr(action, "authority_scope_required", True)
                        agent.s.set_attr(action, "authority_scope_token", scope_token)
                        scope = agent.s.add_node("ControlAuthorityScope", {
                            "scope_token": scope_token,
                            "scope_id": f"target-scope:{step_index}",
                        })
                        if authority_scope_mode != "missing_scope_link":
                            agent.s.add_edge(action, "has_authority_scope", scope, {})
                        if authority_scope_mode == "duplicate_scope":
                            duplicate_scope = agent.s.add_node("ControlAuthorityScope", {
                                "scope_token": scope_token,
                                "scope_id": f"target-scope-duplicate:{step_index}",
                            })
                            agent.s.add_edge(
                                action, "has_authority_scope", duplicate_scope, {})
                        authorization = agent.s.neighbours(
                            action, "has_action_authorization")[0]
                        agent.s.set_attr(
                            authorization, "authority_scope_token",
                            "wrong-target-scope" if authority_scope_mode == "mismatch"
                            and step_index == 2 else scope_token)
                        if authority_scope_mode == "ambiguous" and step_index == 2:
                            duplicate_auth = agent.s.add_node("ActionAuthorization", {
                                "status": "consumed",
                                "request_id": action_attrs["request_id"],
                                "action_key": action_attrs["action_key"],
                                "sink_route": action_attrs["sink_route"],
                                "source_epoch": action_attrs["source_epoch"],
                                "authority_scope_token": scope_token,
                            })
                            agent.s.add_edge(action, "has_action_authorization",
                                             duplicate_auth, {})
                profile_observation = agent.s.add_node(
                    "ProcedureActionProfileObservation", {
                        "status": "verified", "evidence_origin": "native_sink_measurement",
                        "action_request_id": action_attrs["request_id"],
                        "sink_receipt_id": action_attrs["sink_receipt_id"],
                        "source_epoch": action_attrs["source_epoch"],
                        "observed_state_key": instruction[4],
                        "observed_duration": profile[0],
                        "observed_effort": (profile[1],),
                        "observed_intervention_unit": instruction[10],
                    })
                agent.s.add_edge(
                    action, "has_action_profile_observation", profile_observation, {})

        for _ in range(7):
            agent.s.tick(1000)
        families = [family for family in agent.nodes("ProcedureProgramFamily")
                    if set(agent.attrs(family).get("source_models", ())) ==
                    {"model-a", "model-b"}]
        bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                    if agent.attrs(binding).get("target_procedure_id") == "target" and
                    families and agent.attrs(binding).get("family_id") ==
                    agent.attrs(families[0]).get("family_id")]
        return agent, definitions, families, bindings

    expected_profiles = ((1.0, 0.5), (2.0, 1.0), (4.0, 2.0))
    agent, definitions, families, bindings = run_target_profile(expected_profiles)
    assert len(families) == 1
    assert len(bindings) == 1
    target = definitions[2]
    target_steps = sorted(agent.s.neighbours(target, "has_procedure_step"),
                          key=lambda step: agent.attrs(step)["step_index"])
    assert [agent.attrs(step)["projected_effect_duration"] for step in target_steps] == [
        90.0, 90.0, 90.0]
    assert [agent.attrs(step)["effect_duration"] for step in target_steps] == [
        1.0, 2.0, 4.0]
    assert all(agent.attrs(step)["profile_evidence_status"] == "sink_measured"
               for step in target_steps)
    assert agent.attrs(target)["role_program_provenance"] == \
        "sink_measured_action_profiles"

    unmeasured_agent, _definitions, unmeasured_families, unmeasured_bindings = \
        run_target_profile(None)
    assert len(unmeasured_families) == 1
    assert not unmeasured_bindings
    assert not [binding for binding in unmeasured_agent.nodes("ProcedureProgramBinding")
                if unmeasured_agent.attrs(binding).get("target_model_id") == "model-target" and
                unmeasured_agent.attrs(binding).get("status") == "target_qualified"]

    out_of_family_profile = ((1.0, 0.5), (3.0, 1.0), (6.0, 2.0))
    mismatch_agent, _definitions, mismatch_families, mismatch_bindings = \
        run_target_profile(out_of_family_profile)
    assert len(mismatch_families) == 1
    assert not mismatch_bindings
    assert not [binding for binding in mismatch_agent.nodes("ProcedureProgramBinding")
                if mismatch_agent.attrs(binding).get("target_model_id") == "model-target" and
                mismatch_agent.attrs(binding).get("status") == "target_qualified"]

    scoped_agent, scoped_definitions, scoped_families, scoped_bindings = \
        run_target_profile(expected_profiles, authority_scope_mode="matched")
    assert len(scoped_families) == 1
    assert len(scoped_bindings) == 1
    scoped_target = scoped_definitions[2]
    scoped_steps = sorted(scoped_agent.s.neighbours(scoped_target, "has_procedure_step"),
                          key=lambda step: scoped_agent.attrs(step)["step_index"])
    assert [scoped_agent.attrs(step)["authority_scope_token"] for step in scoped_steps] == [
        "target-local:prep_target", "target-local:read_target",
        "target-local:close_target"]
    assert [len(scoped_agent.s.neighbours(step, "has_authority_scope"))
            for step in scoped_steps] == [1, 1, 1]
    assert [scoped_agent.attrs(scoped_agent.s.neighbours(
        step, "has_authority_scope")[0])["scope_token"] for step in scoped_steps] == [
            "target-local:prep_target", "target-local:read_target",
            "target-local:close_target"]

    for scope_mode in ("missing", "missing_scope_link", "mismatch", "ambiguous",
                       "duplicate_scope"):
        rejected_agent, _definitions, rejected_families, rejected_bindings = \
            run_target_profile(expected_profiles, authority_scope_mode=scope_mode)
        assert len(rejected_families) == 1
        assert not rejected_bindings
        assert not [binding for binding in rejected_agent.nodes("ProcedureProgramBinding")
                    if rejected_agent.attrs(binding).get("target_model_id") == "model-target" and
                    rejected_agent.attrs(binding).get("status") == "target_qualified"]


def test_scoped_procedure_call_carries_target_scope_into_native_request():
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "require_authority_scope_for_transfer", 1.0)
    target = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "scoped-target", "version_id": "scoped-target:v1",
        "status": "candidate", "source_model_id": "target-model",
        "evidence_status": "whole_path_receipt_verified", "step_count": 1,
        "program_term": [("step", 0, "inspect", "entry", "goal", 1.0,
                           [[0.0]], [1.0], [[0.0]], [1.0], "unit")],
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", target, {})
    step = agent.s.add_node("ProcedureStep", {
        "step_index": 1, "authority_scope_token": "scope:target-inspection",
    })
    agent.s.add_edge(target, "has_procedure_step", step, {})
    authority_scope = agent.s.add_node("ControlAuthorityScope", {
        "scope_id": "target-inspection", "scope_token": "scope:target-inspection",
    })
    agent.s.add_edge(step, "has_authority_scope", authority_scope, {})
    family = agent.s.add_node("ProcedureProgramFamily", {
        "family_id": "scoped-family", "status": "witnessed_candidate",
    })
    binding = agent.s.add_node("ProcedureProgramBinding", {
        "binding_id": "scoped-binding", "status": "target_qualified",
        "execution_eligible": True, "executable": True,
    })
    agent.s.add_edge(binding, "binds_procedure_family", family, {})
    agent.s.add_edge(binding, "has_target_procedure", target, {})
    agent.s.add_edge(agent.ag, "has_procedure_program_binding", binding, {})
    reflex = agent.s.add_node("Reflex", {
        "name": "inspect", "response": "scope:inspect",
    })
    agent.s.add_edge(agent.ag, "has_reflex", reflex, {})
    call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "scoped-call", "status": "pending", "source_epoch": 3.0,
        "entry_state_key": "entry", "goal_state_key": "goal",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", call, {})
    agent.s.add_edge(call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)

    actions = agent.s.neighbours(call, "has_action_request")
    assert len(actions) == 1
    request_attrs = agent.attrs(actions[0])
    assert request_attrs["authority_scope_required"] is True
    assert request_attrs["authority_scope_token"] == "scope:target-inspection"


def _goal_retrieval_agent(binding_count=1, *, target_model_id="target-model",
                          goal_state_key="goal", enable_retrieval=True,
                          binding_goal_keys=None):
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "evidence_derived_call_binding_selection_enabled",
                     1.0 if enable_retrieval else 0.0)
    binding_goal_keys = tuple(binding_goal_keys or ("goal",) * binding_count)
    assert len(binding_goal_keys) == binding_count
    targets_by_goal = {}
    for goal in dict.fromkeys(binding_goal_keys):
        target = agent.s.add_node("ProcedureDefinition", {
            "procedure_id": f"retrieval-target-{goal}",
            "version_id": f"retrieval-target-{goal}:v1",
            "status": "candidate", "source_model_id": "target-model",
            "evidence_status": "whole_path_receipt_verified", "step_count": 1,
            "program_term": [("step", 0, "inspect", "entry", goal, 1.0,
                               [[0.0]], [1.0], [[0.0]], [1.0], "unit")],
        })
        agent.s.add_edge(agent.ag, "has_procedure_definition", target, {})
        step = agent.s.add_node("ProcedureStep", {
            "step_index": 1, "operation_key": "inspect",
            "precondition_state_key": "entry", "expected_state_key": goal,
        })
        agent.s.add_edge(target, "has_procedure_step", step, {})
        targets_by_goal[goal] = target
    bindings = []
    for index in range(binding_count):
        binding = agent.s.add_node("ProcedureProgramBinding", {
            "binding_id": f"retrieval-binding-{index}",
            "target_model_id": "target-model", "status": "target_qualified",
            "execution_eligible": True, "executable": True,
        })
        agent.s.add_edge(binding, "has_target_procedure",
                         targets_by_goal[binding_goal_keys[index]], {})
        agent.s.add_edge(agent.ag, "has_procedure_program_binding", binding, {})
        bindings.append(binding)
    reflex = agent.s.add_node("Reflex", {
        "name": "inspect", "response": "native:inspect",
    })
    agent.s.add_edge(agent.ag, "has_reflex", reflex, {})
    call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "retrieval-call", "status": "pending", "source_epoch": 3.0,
        "target_model_id": target_model_id,
        "entry_state_key": "entry", "goal_state_key": goal_state_key,
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", call, {})
    return agent, call, bindings


def test_goal_context_retrieves_only_unique_qualified_procedure_binding():
    agent, call, bindings = _goal_retrieval_agent()
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.s.neighbours(call, "calls_through_binding") == bindings
    assert agent.attrs(call)["status"] == "running"
    assert agent.attrs(call)["binding_retrieval_status"] == "selected_unique"
    assert agent.attrs(call)["retrieval_binding_population_count"] == 1
    assert agent.attrs(call)["retrieval_model_eligible_count"] == 1
    assert agent.attrs(call)["retrieval_exact_match_count"] == 1
    actions = agent.s.neighbours(call, "has_action_request")
    assert len(actions) == 1
    assert agent.attrs(actions[0])["action_key"] == "inspect"
    assert agent.attrs(actions[0])["candidate_provenance"] == "procedure_binding"


def test_goal_context_selects_matching_binding_among_different_goal_procedures():
    agent, call, bindings = _goal_retrieval_agent(
        2, binding_goal_keys=("goal", "other-goal"))
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.s.neighbours(call, "calls_through_binding") == [bindings[0]]
    assert agent.attrs(call)["status"] == "running"
    assert agent.attrs(call)["retrieval_binding_population_count"] == 2
    assert agent.attrs(call)["retrieval_model_eligible_count"] == 2
    assert agent.attrs(call)["retrieval_exact_match_count"] == 1
    assert [agent.attrs(action)["action_key"] for action in
            agent.s.neighbours(call, "has_action_request")] == ["inspect"]


@pytest.mark.parametrize(("binding_count", "target_model_id", "goal_state_key",
                          "enable_retrieval", "expected_status"), [
    (2, "target-model", "goal", True,
     "abstained_ambiguous_procedure_binding"),
    (1, "other-model", "goal", True,
     "abstained_no_eligible_procedure_binding"),
    (1, "target-model", "other-goal", True,
     "abstained_no_eligible_procedure_binding"),
    (1, None, "goal", True,
     "abstained_missing_target_model_context"),
    (1, "target-model", "goal", False, "pending"),
])
def test_goal_context_retrieval_abstains_on_ambiguity_or_missing_evidence(
        binding_count, target_model_id, goal_state_key, enable_retrieval,
        expected_status):
    agent, call, _bindings = _goal_retrieval_agent(
        binding_count, target_model_id=target_model_id,
        goal_state_key=goal_state_key, enable_retrieval=enable_retrieval)
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.attrs(call)["status"] == expected_status
    assert agent.s.neighbours(call, "calls_through_binding") == []
    assert agent.s.neighbours(call, "has_action_request") == []
    if enable_retrieval:
        assert agent.attrs(call)["binding_retrieval_status"].startswith("abstained_")
        assert agent.attrs(call)["retrieval_binding_population_count"] == binding_count
        assert agent.attrs(call)["retrieval_exact_match_count"] == (
            binding_count if expected_status ==
            "abstained_ambiguous_procedure_binding" else 0)


def _target_branch_history(agent, target, *, request_id, operation,
                           context_id="heldout-blocked", epoch=7.0):
    action = agent.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": request_id,
        "action_key": operation, "sink_route": f"native:{operation}",
        "source_epoch": epoch, "sink_receipt_id": f"receipt:{request_id}",
        "precondition_state_key": "target-blocked",
        "expected_state_key": "target-ready", "effect_duration": 1.0,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [[0.0]],
        "intervention_unit": "joule",
    })
    authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": request_id,
        "action_key": operation, "sink_route": f"native:{operation}",
        "source_epoch": epoch,
    })
    observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": request_id,
        "sink_receipt_id": f"receipt:{request_id}", "source_epoch": epoch,
        "observed_state_key": "target-ready",
    })
    evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
        "evidence_id": f"evidence:{request_id}",
        "procedure_version_id": "target-branch:v1", "revision_step_index": 0,
        "evidence_role": "recovery_branch", "task_context_id": context_id,
        "status": "receipt_verified_step_success",
    })
    agent.s.add_edge(action, "has_action_authorization", authorization, {})
    agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
    agent.s.add_edge(evidence, "has_step_action_request", action, {})
    agent.s.add_edge(target, "has_branch_evidence", evidence, {})
    return action, evidence


def test_target_branch_role_is_inferred_from_receipt_and_ambiguity_abstains():
    agent = _procedure_family_agent()

    def target_procedure(procedure_id):
        target = agent.s.add_node("ProcedureDefinition", {
            "procedure_id": procedure_id, "version_id": "target-branch:v1",
            "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
            "transfer_partition_role": "target_held_out",
            "recovery_branch_step_index": 0,
            "recovery_branch_guard_state": "target-blocked",
            "recovery_branch_resume_state": "target-ready",
        })
        agent.s.add_edge(agent.ag, "has_procedure_definition", target, {})
        return target

    resolved = target_procedure("resolved-target")
    _target_branch_history(agent, resolved, request_id="resolved-request",
                           operation="target_specific_recovery")

    ambiguous = target_procedure("ambiguous-target")
    _target_branch_history(agent, ambiguous, request_id="ambiguous-request-a",
                           operation="candidate_recovery_a")
    _target_branch_history(agent, ambiguous, request_id="ambiguous-request-b",
                           operation="candidate_recovery_b")

    for _ in range(5):
        agent.s.tick(1000)

    resolved_steps = agent.s.neighbours(resolved, "has_recovery_branch_step")
    assert len(resolved_steps) == 1
    resolved_attrs = agent.attrs(resolved_steps[0])
    assert resolved_attrs["operation_key"] == "target_specific_recovery"
    assert resolved_attrs["precondition_state_key"] == "target-blocked"
    assert resolved_attrs["expected_state_key"] == "target-ready"
    assert resolved_attrs["provenance"] == "target_native_receipt_role_inference"
    assert resolved_attrs["binding_status"] == "target_receipt_derived_candidate"
    assert not agent.s.neighbours(ambiguous, "has_recovery_branch_step")


def test_target_branch_keeps_g3_scope_only_from_its_receipt_lineage():
    agent = _procedure_family_agent()
    target = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "scoped-target-branch", "version_id": "target-branch:v1",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "transfer_partition_role": "target_held_out",
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "target-blocked",
        "recovery_branch_resume_state": "target-ready",
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", target, {})
    action, evidence = _target_branch_history(
        agent, target, request_id="scoped-branch-request",
        operation="target_specific_recovery", context_id="scoped-branch-context")
    scope = agent.s.add_node("ControlAuthorityScope", {
        "scope_id": "target-branch-control", "scope_token": "scope:target-branch",
    })
    authorization = agent.s.neighbours(action, "has_action_authorization")[0]
    for node, key, value in (
        (action, "task_context_id", "scoped-branch-context"),
        (action, "authority_scope_required", True),
        (action, "authority_scope_token", "scope:target-branch"),
        (authorization, "authority_scope_token", "scope:target-branch"),
    ):
        agent.s.set_attr(node, key, value)
    agent.s.add_edge(action, "has_authority_scope", scope, {})

    for _ in range(5):
        agent.s.tick(1000)

    branch_steps = agent.s.neighbours(target, "has_recovery_branch_step")
    assert len(branch_steps) == 1
    branch = branch_steps[0]
    assert agent.s.neighbours(branch, "has_revision_step_evidence") == [evidence]
    assert agent.s.neighbours(branch, "has_authority_scope") == [scope]
    assert agent.attrs(branch)["authority_scope_token"] == "scope:target-branch"


@pytest.mark.parametrize("scope_mode, qualifies", [
    ("matching", True), ("missing", False), ("mismatched", False),
])
def test_local_branch_qualification_respects_enabled_authority_scope(scope_mode, qualifies):
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "independent_branch_qualification_enabled", 1.0)
    agent.s.set_attr(policy, "require_authority_scope_for_transfer", 1.0)
    target = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": f"scope-local-{scope_mode}", "version_id": f"scope-local-{scope_mode}:v1",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "blocked", "recovery_branch_resume_state": "ready",
        "program_term": [("step", 0, "continue", "ready", "goal", 1.0,
                           [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
                          ("step", 1, "finish", "ready", "goal", 1.0,
                           [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", target, {})
    branch = agent.s.add_node("ProcedureStep", {
        "step_id": f"scope-local-{scope_mode}:branch", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "provenance": "guarded_expansion_branch_two_context_native_receipts",
        "operation_key": "recover", "precondition_state_key": "blocked",
        "expected_state_key": "ready", "effect_duration": 1.0,
        "required_effort": [1.0], "intervention_unit": "joule",
        "source_request_id": "scope-local-a", "source_receipt_id": "scope-receipt-a",
        "source_epoch": 4.0,
    })
    agent.s.add_edge(target, "has_recovery_branch_step", branch, {})
    branch_scope = agent.s.add_node("ControlAuthorityScope", {
        "scope_id": "scope-local", "scope_token": "scope:local",
    })
    if scope_mode != "missing":
        agent.s.add_edge(branch, "has_authority_scope", branch_scope, {})
        agent.s.set_attr(branch, "authority_scope_token", "scope:local")
    for suffix, context in (("a", "context-a"), ("b", "context-b")):
        token = "scope:other" if scope_mode == "mismatched" and suffix == "b" else "scope:local"
        request_id = f"scope-local-{suffix}"
        receipt_id = f"scope-receipt-{suffix}"
        action = agent.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": request_id, "task_context_id": context,
            "action_key": "recover", "sink_route": "native:recover", "source_epoch": 4.0,
            "sink_receipt_id": receipt_id, "precondition_state_key": "blocked",
            "expected_state_key": "ready", "authority_scope_required": True,
            "authority_scope_token": token,
        })
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id, "action_key": "recover",
            "sink_route": "native:recover", "source_epoch": 4.0,
            "authority_scope_token": token,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": 4.0,
            "observed_state_key": "ready",
        })
        evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"scope-evidence-{suffix}", "procedure_version_id": f"scope-local-{scope_mode}:v1",
            "revision_step_index": 0, "branch_program_index": 0,
            "evidence_role": "recovery_branch", "task_context_id": context,
            "status": "receipt_verified_step_success",
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        agent.s.add_edge(evidence, "has_step_action_request", action, {})
        agent.s.add_edge(branch, "has_revision_step_evidence", evidence, {})
        if scope_mode != "missing":
            action_scope = agent.s.add_node("ControlAuthorityScope", {
                "scope_id": f"action-scope-{suffix}", "scope_token": token,
            })
            agent.s.add_edge(action, "has_authority_scope", action_scope, {})
    for _ in range(4):
        agent.s.tick(1000)
    bindings = agent.s.neighbours(agent.ag, "has_procedure_branch_program_binding")
    scoped_bindings = [node for node in bindings if agent.attrs(node).get(
        "target_procedure_id") == f"scope-local-{scope_mode}"]
    assert bool(scoped_bindings) is qualifies


@pytest.mark.parametrize(
    "source_scope_mode, target_scope_mode, family_forms, qualifies", [
    ("matching", "matching", True, True),
    ("matching", "missing", True, False),
    ("matching", "mismatched", True, False),
    ("missing", "matching", False, False),
    ("mismatched", "matching", False, False),
])
def test_cross_domain_branch_family_requires_target_receipt_scope(
        source_scope_mode, target_scope_mode, family_forms, qualifies):
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "branch_transfer_enabled", 1.0)
    agent.s.set_attr(policy, "require_shared_capability_invariant_for_transfer", 0.0)
    agent.s.set_attr(policy, "require_authority_scope_for_transfer", 1.0)
    shared_scope = agent.s.add_node("ControlAuthorityScope", {
        "scope_id": "branch-family-scope", "scope_token": "scope:branch-family",
    })

    def add_revision(procedure_id, model_id, role, prefix, scope_mode):
        source = role == "source_witness"
        guard = f"{prefix}-blocked"
        resume = f"{prefix}-ready"
        operation = f"recover_{prefix}"
        version_id = f"{procedure_id}:v1"
        contexts = ("context-a", "context-b") if source else ("target-context",)
        definition = agent.s.add_node("ProcedureDefinition", {
            "procedure_id": procedure_id, "version_id": version_id,
            "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
            "evidence_status": "revision_held_out_receipts_verified",
            "feedback_chain_status": "verified", "transfer_partition_role": role,
            "source_model_id": model_id, "source_task_id": f"task:{model_id}",
            "recovery_branch_step_index": 0,
            "recovery_branch_guard_state": guard,
            "recovery_branch_resume_state": resume,
            "program_term": [("step", 0, f"inspect_{prefix}", f"{prefix}-start", resume,
                              1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
                             ("step", 1, f"finish_{prefix}", resume, f"{prefix}-goal",
                              1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
            "recovery_branch_program_term": [("step", 0, operation, guard, resume,
                                              1.0, [[0.0]], [1.0], [[0.0]], [1.0], "joule")],
        })
        agent.s.add_edge(agent.ag, "has_procedure_definition", definition, {})
        branch = agent.s.add_node("ProcedureStep", {
            "step_id": f"{version_id}:branch", "step_index": 1,
            "branch_step_index": 0, "binding_status": "source_local_verified",
            "provenance": "guarded_expansion_branch_two_context_native_receipts",
            "operation_key": operation, "precondition_state_key": guard,
            "expected_state_key": resume, "effect_duration": 1.0,
            "required_effort": [1.0], "intervention_unit": "joule",
            "source_request_id": f"{procedure_id}:{contexts[0]}",
            "source_receipt_id": f"receipt:{procedure_id}:{contexts[0]}",
            "source_epoch": 5.0,
            "authority_scope_token": "scope:branch-family",
        })
        agent.s.add_edge(definition, "has_recovery_branch_step", branch, {})
        agent.s.add_edge(branch, "has_authority_scope", shared_scope, {})
        for index, context_suffix in enumerate(contexts):
            request_id = f"{procedure_id}:{context_suffix}"
            receipt_id = f"receipt:{request_id}"
            token = "scope:branch-family"
            action_scope = shared_scope
            if scope_mode == "missing":
                action_scope = None
            elif scope_mode == "mismatched":
                token = "scope:other"
                action_scope = agent.s.add_node("ControlAuthorityScope", {
                    "scope_id": f"{procedure_id}:other-scope:{index}",
                    "scope_token": token,
                })
            action = agent.s.add_node("ActionRequest", {
                "status": "emitted", "request_id": request_id,
                "task_context_id": context_suffix, "action_key": operation,
                "sink_route": f"native:{operation}", "source_epoch": 5.0 + index,
                "sink_receipt_id": receipt_id, "precondition_state_key": guard,
                "expected_state_key": resume, "authority_scope_required": True,
                "authority_scope_token": token,
            })
            authorization = agent.s.add_node("ActionAuthorization", {
                "status": "consumed", "request_id": request_id,
                "action_key": operation, "sink_route": f"native:{operation}",
                "source_epoch": 5.0 + index, "authority_scope_token": token,
            })
            observation = agent.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": receipt_id, "source_epoch": 5.0 + index,
                "observed_state_key": resume,
            })
            evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
                "evidence_id": f"evidence:{request_id}",
                "procedure_version_id": version_id, "revision_step_index": 0,
                "branch_program_index": 0, "evidence_role": "recovery_branch",
                "task_context_id": context_suffix,
                "status": "receipt_verified_step_success",
            })
            agent.s.add_edge(action, "has_action_authorization", authorization, {})
            agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
            if action_scope is not None:
                agent.s.add_edge(action, "has_authority_scope", action_scope, {})
            agent.s.add_edge(evidence, "has_step_action_request", action, {})
            agent.s.add_edge(branch, "has_revision_step_evidence", evidence, {})
        return definition

    add_revision("scope-source-a", "domain-a", "source_witness", "a", source_scope_mode)
    add_revision("scope-source-b", "domain-b", "source_witness", "b", source_scope_mode)
    target_id = f"scope-target-{target_scope_mode}"
    add_revision(target_id, "domain-target", "target_held_out", "target",
                 target_scope_mode)

    for _ in range(5):
        agent.s.tick(1000)

    source_families = [family for family in agent.nodes("ProcedureBranchProgramFamily")
                       if set(agent.attrs(family).get("source_models", ())) ==
                       {"domain-a", "domain-b"}]
    assert bool(source_families) is family_forms
    target_bindings = [binding for binding in agent.nodes("ProcedureBranchProgramBinding")
                       if agent.attrs(binding).get("target_procedure_id") == target_id]
    assert bool(target_bindings) is qualifies


def test_simplified_revision_sources_respect_transfer_partition():
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "branch_transfer_enabled", 1.0)
    agent.s.set_attr(policy, "source_assisted_target_qualification_enabled", 1.0)
    agent.s.set_attr(policy, "require_shared_capability_invariant_for_transfer", 0.0)

    def add_requalified_revision(procedure_id, model_id, task_id, actions,
                                 parent_id, prior_context, witness_prefix):
        revision = _procedure_definition(
            agent, procedure_id, model_id, task_id, actions)
        version_id = f"{procedure_id}:simplified:v2"
        proposal_id = f"{procedure_id}:simplification-proposal"
        for key, value in {
            "version_id": version_id,
            "revision_kind": "simplify_remove_step",
            "parent_procedure_id": parent_id,
            "revision_proposal_id": proposal_id,
            "revision_evaluation_id": f"{procedure_id}:prior-evaluation",
            "transfer_partition_role": "target_held_out",
            "evidence_status": "revision_held_out_receipts_verified",
        }.items():
            agent.s.set_attr(revision, key, value)
        parent = _procedure_definition(
            agent, f"{parent_id}-source", model_id, f"{task_id}-parent",
            [("removed_prepare", actions[0][1], actions[0][1], "joule"), *actions])
        agent.s.set_attr(parent, "status", "superseded")
        agent.s.add_edge(revision, "revises_procedure", parent, {})
        steps = []
        for index, instruction in enumerate(agent.attrs(revision)["program_term"], start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_id": f"{version_id}:step:{index}", "step_index": index,
                "binding_status": "source_local_verified",
                "operation_key": instruction[2],
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "effect_values": instruction[6],
                "required_effort": instruction[7], "effect_times": instruction[8],
                "effect_widths": instruction[9], "intervention_unit": instruction[10],
                "source_request_id": f"{procedure_id}:old-request:{index}",
                "source_receipt_id": f"{procedure_id}:old-receipt:{index}",
                "source_epoch": 10.0,
            })
            agent.s.add_edge(revision, "has_procedure_step", step, {})
            steps.append(step)
        prior = agent.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": f"{procedure_id}:prior-evaluation",
            "status": "held_out_evaluation_passed",
            "transfer_partition_role": "target_held_out",
            "target_context_pair": (f"{prior_context}-a", f"{prior_context}-b"),
        })
        witness_contexts = (f"{witness_prefix}-fresh-a", f"{witness_prefix}-fresh-b")
        witness = agent.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": f"{procedure_id}:fresh-evaluation",
            "status": "held_out_evaluation_passed",
            "transfer_partition_role": "source_witness",
            "held_out_case_count": 2, "receipt_verified_history_count": 2,
            "target_context_pair": witness_contexts,
            "all_receipts_verified": True, "coverage_preserved": True,
            "constraints_preserved": True, "regression_count": 0,
            "false_activation_count": 0,
        })
        agent.s.add_edge(revision, "has_revision_evaluation", prior, {})
        agent.s.add_edge(revision, "has_revision_evaluation", witness, {})
        proposal = agent.s.add_node("ProcedureRevisionProposal", {
            "proposal_id": proposal_id, "revision_kind": "simplify_remove_step",
            "status": "held_out_candidate_version_created",
        })
        agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", proposal, {})
        agent.s.add_edge(proposal, "produced_revision", revision, {})
        agent.s.add_edge(proposal, "has_revision_evaluation", prior, {})
        agent.s.add_edge(proposal, "has_revision_evaluation", witness, {})
        for step in steps:
            step_attrs = agent.attrs(step)
            step_index = int(step_attrs["step_index"]) - 1
            for context_index, context in enumerate(witness_contexts):
                epoch = 80.0 + context_index
                request_id = f"{context}:request:{step_index}"
                receipt_id = f"{context}:receipt:{step_index}"
                route = f"{context}:native-sink"
                evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
                    "procedure_version_id": version_id,
                    "revision_step_index": step_index,
                    "evidence_role": "simplified_program_step",
                    "task_context_id": context,
                    "status": "receipt_verified_step_success",
                })
                agent.s.add_edge(witness, "has_revision_step_evidence", evidence, {})
                action = agent.s.add_node("ActionRequest", {
                    "request_id": request_id, "task_context_id": context,
                    "status": "emitted", "action_key": step_attrs["operation_key"],
                    "precondition_state_key": step_attrs["precondition_state_key"],
                    "expected_state_key": step_attrs["expected_state_key"],
                    "source_epoch": epoch, "sink_route": route,
                    "sink_receipt_id": receipt_id,
                })
                agent.s.add_edge(evidence, "has_step_action_request", action, {})
                authorization = agent.s.add_node("ActionAuthorization", {
                    "status": "consumed", "request_id": request_id,
                    "action_key": step_attrs["operation_key"],
                    "sink_route": route, "source_epoch": epoch,
                })
                observation = agent.s.add_node("ProcedureActionObservation", {
                    "status": "verified", "action_request_id": request_id,
                    "sink_receipt_id": receipt_id, "source_epoch": epoch,
                    "observed_state_key": step_attrs["expected_state_key"],
                })
                agent.s.add_edge(action, "has_action_authorization", authorization, {})
                agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        return revision, witness_contexts

    sources = [
        add_requalified_revision(
            "simplified-space-v2", "space-model", "space-task-v2",
            [("probe_space", "space-start", "space-mid", "joule"),
             ("finish_space", "space-mid", "space-goal", "joule")],
            "space-parent-v1", "space-prior", "space"),
        add_requalified_revision(
            "simplified-record-v2", "record-model", "record-task-v2",
            [("read_record", "record-start", "record-mid", "joule"),
             ("finish_record", "record-mid", "record-goal", "joule")],
            "record-parent-v1", "record-prior", "record"),
    ]
    for revision, _contexts in sources:
        assert agent.attrs(revision)["transfer_partition_role"] == "target_held_out"

    held_out = _procedure_definition(
        agent, "held-out-simplification-v2", "target-model", "target-task-v2",
        [("inspect_cell", "cell-start", "cell-mid", "joule"),
         ("finish_cell", "cell-mid", "cell-goal", "joule")])
    agent.s.set_attr(held_out, "transfer_partition_role", "target_held_out")
    for index, instruction in enumerate(agent.attrs(held_out)["program_term"], start=1):
        step = agent.s.add_node("ProcedureStep", {
            "step_id": f"held-out-simplification-v2:step:{index}",
            "step_index": index, "binding_status": "source_local_verified",
            "source_request_id": f"held-out-local-request-{index}",
            "source_receipt_id": f"held-out-local-receipt-{index}",
            "source_epoch": 90.0, "operation_key": instruction[2],
            "precondition_state_key": instruction[3],
            "expected_state_key": instruction[4],
            "effect_duration": instruction[5], "effect_values": instruction[6],
            "required_effort": instruction[7], "effect_times": instruction[8],
            "effect_widths": instruction[9], "intervention_unit": instruction[10],
        })
        agent.s.add_edge(held_out, "has_procedure_step", step, {})
        _link_verified_source_step(agent, held_out, step, epoch=90.0)

    for _ in range(4):
        agent.s.tick(1000)

    assert all(agent.attrs(revision)["transfer_partition_role"] == "source_witness"
               for revision, _contexts in sources)
    assert all(agent.attrs(revision)["source_witness_context_pair"] == contexts
               for revision, contexts in sources)
    families = agent.nodes("ProcedureProgramFamily")
    assert len(families) == 1, [agent.attrs(family) for family in families]
    family = families[0]
    assert set(agent.attrs(family)["source_models"]) == {"space-model", "record-model"}
    assert set(agent.attrs(family)["source_evidence_statuses"]) == {
        "revision_held_out_receipts_verified"}
    assert {agent.attrs(node)["procedure_id"] for node in
            agent.s.neighbours(family, "has_source_procedure")} == {
                "simplified-space-v2", "simplified-record-v2"}
    assert "target-model" not in agent.attrs(family)["source_models"]
    target_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                       if agent.attrs(binding).get("target_procedure_id") ==
                       "held-out-simplification-v2" and
                       agent.attrs(binding).get("family_id") ==
                       agent.attrs(family).get("family_id")]
    assert len(target_bindings) == 1, [agent.attrs(binding) for binding in
                                      agent.nodes("ProcedureProgramBinding")]
    assert agent.attrs(target_bindings[0])["status"] == "target_qualified"
    assert agent.attrs(target_bindings[0])["binding_status"] == \
        "source_family_plus_one_target_history"


@pytest.mark.parametrize("linked_failure", [False, True])
def test_simplified_target_revision_needs_fresh_receipts_for_every_step_before_source_reuse(
        linked_failure):
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "branch_transfer_enabled", 1.0)
    revision = _procedure_definition(
        agent, "simplified-target-v2", "target-model", "target-task-v2",
        [("inspect_target", "target-start", "target-mid", "joule"),
         ("finish_target", "target-mid", "target-goal", "joule")])
    for key, value in {
        "version_id": "simplified-target-v2:held-out:v1",
        "revision_kind": "simplify_remove_step",
        "parent_procedure_id": "target-parent-v1",
        "revision_evaluation_id": "target-first-evaluation",
        "revision_proposal_id": "simplified-target-v2:proposal",
        "transfer_partition_role": "target_held_out",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified",
    }.items():
        agent.s.set_attr(revision, key, value)
    steps = []
    for index, instruction in enumerate(agent.attrs(revision)["program_term"], start=1):
        step = agent.s.add_node("ProcedureStep", {
            "step_id": f"simplified-target-v2:step:{index}",
            "step_index": index, "binding_status": "source_local_verified",
            "operation_key": instruction[2],
            "precondition_state_key": instruction[3],
            "expected_state_key": instruction[4],
            "source_request_id": f"target-initial-request-{index}",
            "source_receipt_id": f"target-initial-receipt-{index}",
            "source_epoch": 10.0,
        })
        agent.s.add_edge(revision, "has_procedure_step", step, {})
        steps.append(step)
    prior = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "target-first-evaluation",
        "status": "held_out_evaluation_passed",
        "transfer_partition_role": "target_held_out",
        "target_context_pair": ("target-first-a", "target-first-b"),
    })
    witness = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "target-fresh-evaluation",
        "status": "held_out_evaluation_passed",
        "transfer_partition_role": "source_witness",
        "held_out_case_count": 2,
        "receipt_verified_history_count": 2,
        "target_context_pair": ("target-fresh-a", "target-fresh-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0,
    })
    agent.s.add_edge(revision, "has_revision_evaluation", prior, {})
    agent.s.add_edge(revision, "has_revision_evaluation", witness, {})
    proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "simplified-target-v2:proposal",
        "revision_kind": "simplify_remove_step",
        "status": "held_out_candidate_version_created",
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", proposal, {})
    agent.s.add_edge(proposal, "produced_revision", revision, {})
    agent.s.add_edge(proposal, "has_revision_evaluation", prior, {})
    agent.s.add_edge(proposal, "has_revision_evaluation", witness, {})
    if linked_failure:
        failed = agent.s.add_node("ProcedureRevisionEvaluation", {
            "evaluation_id": "target-known-regression",
            "status": "held_out_evaluation_failed",
            "transfer_partition_role": "target_held_out",
            "regression_count": 1,
        })
        agent.s.add_edge(proposal, "has_revision_evaluation", failed, {})

    def add_step_witness(step, context, suffix):
        step_attrs = agent.attrs(step)
        index = int(step_attrs["step_index"]) - 1
        epoch = 50.0 if suffix == "a" else 51.0
        request_id = f"fresh-{suffix}-request-{index}"
        receipt_id = f"fresh-{suffix}-receipt-{index}"
        evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"{context}:step:{index}",
            "procedure_version_id": "simplified-target-v2:held-out:v1",
            "revision_step_index": index,
            "evidence_role": "simplified_program_step",
            "task_context_id": context,
            "status": "receipt_verified_step_success",
        })
        agent.s.add_edge(witness, "has_revision_step_evidence", evidence, {})
        action = agent.s.add_node("ActionRequest", {
            "request_id": request_id, "task_context_id": context,
            "status": "emitted", "action_key": step_attrs["operation_key"],
            "precondition_state_key": step_attrs["precondition_state_key"],
            "expected_state_key": step_attrs["expected_state_key"],
            "source_epoch": epoch, "sink_route": f"native:{suffix}",
            "sink_receipt_id": receipt_id,
        })
        agent.s.add_edge(evidence, "has_step_action_request", action, {})
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": step_attrs["operation_key"],
            "sink_route": f"native:{suffix}", "source_epoch": epoch,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": epoch,
            "observed_state_key": step_attrs["expected_state_key"],
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        return evidence

    fresh_contexts = ("target-fresh-a", "target-fresh-b")
    for step in steps:
        add_step_witness(step, fresh_contexts[0], "a")
        add_step_witness(step, fresh_contexts[1], "b")
    for _ in range(4):
        agent.s.tick(1000)
    expected_role = "target_held_out" if linked_failure else "source_witness"
    assert agent.attrs(revision)["transfer_partition_role"] == expected_role, {
        "rules": [(rule, agent.attrs(rule)) for rule in agent.s.nodes("Rule")
                  if "simplified_target_revision_from_fresh_step" in
                  str(agent.attrs(rule).get("name", ""))],
        "revision": agent.attrs(revision),
        "proposal": agent.attrs(proposal),
        "evals": [agent.attrs(node) for node in
                  agent.s.neighbours(proposal, "has_revision_evaluation")],
        "policy": agent.attrs(policy),
    }
    if linked_failure:
        assert "source_witness_evaluation_id" not in agent.attrs(revision)
    else:
        assert agent.attrs(revision)["source_witness_evaluation_id"] == \
            "target-fresh-evaluation"
        assert agent.attrs(revision)["source_witness_context_pair"] == fresh_contexts


def test_simplified_target_revision_stays_target_only_if_any_fresh_step_receipt_is_missing():
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "branch_transfer_enabled", 1.0)
    revision = _procedure_definition(
        agent, "incomplete-simplified-target-v2", "target-model", "target-task-v2",
        [("inspect_target", "target-start", "target-mid", "joule"),
         ("finish_target", "target-mid", "target-goal", "joule")])
    for key, value in {
        "version_id": "incomplete-simplified-target-v2:held-out:v1",
        "revision_kind": "simplify_remove_step", "parent_procedure_id": "target-parent-v1",
        "revision_evaluation_id": "incomplete-first-evaluation",
        "revision_proposal_id": "incomplete-simplified-target-v2:proposal",
        "transfer_partition_role": "target_held_out",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified",
    }.items():
        agent.s.set_attr(revision, key, value)
    steps = []
    for index, instruction in enumerate(agent.attrs(revision)["program_term"], start=1):
        step = agent.s.add_node("ProcedureStep", {
            "step_id": f"incomplete-simplified-target-v2:step:{index}",
            "step_index": index, "operation_key": instruction[2],
            "precondition_state_key": instruction[3],
            "expected_state_key": instruction[4],
            "source_request_id": f"target-initial-request-{index}",
            "source_receipt_id": f"target-initial-receipt-{index}",
            "source_epoch": 10.0,
        })
        agent.s.add_edge(revision, "has_procedure_step", step, {})
        steps.append(step)
    prior = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "incomplete-first-evaluation",
        "status": "held_out_evaluation_passed",
        "transfer_partition_role": "target_held_out",
        "target_context_pair": ("target-first-a", "target-first-b"),
    })
    witness = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "incomplete-fresh-evaluation",
        "status": "held_out_evaluation_passed",
        "transfer_partition_role": "source_witness", "held_out_case_count": 2,
        "receipt_verified_history_count": 2,
        "target_context_pair": ("target-fresh-a", "target-fresh-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0,
    })
    agent.s.add_edge(revision, "has_revision_evaluation", prior, {})
    agent.s.add_edge(revision, "has_revision_evaluation", witness, {})
    proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "incomplete-simplified-target-v2:proposal",
        "revision_kind": "simplify_remove_step",
        "status": "held_out_candidate_version_created",
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", proposal, {})
    agent.s.add_edge(proposal, "produced_revision", revision, {})
    agent.s.add_edge(proposal, "has_revision_evaluation", prior, {})
    agent.s.add_edge(proposal, "has_revision_evaluation", witness, {})
    # Only the first procedure step is witnessed in both fresh contexts.
    for suffix, context in (("a", "target-fresh-a"), ("b", "target-fresh-b")):
        step = steps[0]
        step_attrs = agent.attrs(step)
        request_id = f"incomplete-{suffix}-request"
        receipt_id = f"incomplete-{suffix}-receipt"
        evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
            "procedure_version_id": "incomplete-simplified-target-v2:held-out:v1",
            "revision_step_index": 0, "evidence_role": "simplified_program_step",
            "task_context_id": context, "status": "receipt_verified_step_success",
        })
        agent.s.add_edge(witness, "has_revision_step_evidence", evidence, {})
        action = agent.s.add_node("ActionRequest", {
            "request_id": request_id, "task_context_id": context, "status": "emitted",
            "action_key": step_attrs["operation_key"],
            "precondition_state_key": step_attrs["precondition_state_key"],
            "expected_state_key": step_attrs["expected_state_key"],
            "source_epoch": 60.0, "sink_route": f"incomplete:{suffix}",
            "sink_receipt_id": receipt_id,
        })
        agent.s.add_edge(evidence, "has_step_action_request", action, {})
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": step_attrs["operation_key"],
            "sink_route": f"incomplete:{suffix}", "source_epoch": 60.0,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": 60.0,
            "observed_state_key": step_attrs["expected_state_key"],
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.attrs(revision)["transfer_partition_role"] == "target_held_out"
    assert "source_witness_evaluation_id" not in agent.attrs(revision)


def test_different_length_sources_without_step_lineage_do_not_form_a_family():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "spatial-source-with-prefix", "spatial-model", "spatial-task",
        [("prepare_space", "s0", "s1", "joule", 1.0, 1.0),
         ("inspect_space", "s1", "s2", "joule", 4.0, 2.0),
         ("finish_space", "s2", "s3", "joule", 5.0, 3.0)])
    source_b = _procedure_definition(
        agent, "records-source-with-wrappers", "records-model", "records-task",
        [("open_records", "r0", "r1", "joule", 1.0, 1.0),
         ("normalize_records", "r1", "r2", "joule", 2.0, 1.0),
         ("read_record", "r2", "r3", "joule", 4.0, 2.0),
         ("finish_record", "r3", "r4", "joule", 5.0, 3.0),
         ("close_records", "r4", "r5", "joule", 3.0, 1.0)])
    for procedure, prefix in ((source_a, "forged-a"), (source_b, "forged-b")):
        for index, instruction in enumerate(agent.attrs(procedure)["program_term"], start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "source_epoch": 1.0, "operation_key": instruction[2],
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "required_effort": instruction[7],
                "intervention_unit": instruction[10],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
    for _ in range(5):
        agent.s.tick(1000)

    # Receipt-looking scalar IDs alone cannot mint even a segment candidate.
    assert not agent.nodes("ProcedureProgramFamily")
    assert not agent.nodes("ProcedureSegmentCandidate")


def test_different_length_sources_reuse_one_verified_shared_segment():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "segment-source-a", "segment-model-a", "segment-task-a",
        [("prepare", "a0", "a1", "u", 1, 1),
         ("inspect", "a1", "a2", "u", 4, 2),
         ("finish", "a2", "a3", "u", 5, 3)])
    source_b = _procedure_definition(
        agent, "segment-source-b", "segment-model-b", "segment-task-b",
        [("open", "b0", "b1", "u", 1, 1),
         ("normalize", "b1", "b2", "u", 2, 1),
         ("read", "b2", "b3", "u", 4, 2),
         ("close", "b3", "b4", "u", 5, 3),
         ("finish", "b4", "b5", "u", 3, 1)])

    for procedure, prefix, profiles, states in (
        (source_a, "a", [(1, 1), (4, 2), (5, 3)], ["a0", "a1", "a2", "a3"]),
        (source_b, "b", [(1, 1), (2, 1), (4, 2), (5, 3), (3, 1)],
         ["b0", "b1", "b2", "b3", "b4", "b5"]),
    ):
        for index, (duration, effort) in enumerate(profiles, start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "effect_duration": float(duration), "required_effort": [float(effort)],
                "intervention_unit": "u", "precondition_state_key": states[index - 1],
                "expected_state_key": states[index],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)

    for _ in range(5):
        agent.s.tick(1000)

    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("shared_component") == "verified_contiguous_segment"]
    assert len(families) == 1, [
        (agent.attrs(candidate).get("step_count"),
         agent.attrs(candidate).get("source_pair"),
         agent.attrs(candidate).get("source_start_indices"),
         agent.attrs(candidate).get("status"))
        for candidate in agent.nodes("ProcedureSegmentCandidate")]
    attrs = agent.attrs(families[0])
    assert attrs["step_count"] == 2
    assert attrs["source_pair"] == ("segment-source-a", "segment-source-b")
    assert attrs["source_trace_step_counts"] == (3.0, 5.0)
    assert attrs["executable"] is False

    _procedure_definition(
        agent, "segment-target", "segment-model-target", "segment-task-target",
        [("begin", "t0", "t1", "u", 2, 1),
         ("inspect", "t1", "t2", "u", 4, 2),
         ("finish", "t2", "t3", "u", 5, 3),
         ("close", "t3", "t4", "u", 3, 1)])
    for _ in range(4):
        agent.s.tick(1000)
    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") == "segment-target"]
    assert len(bindings) == 1
    assert agent.attrs(bindings[0])["matched_target_start_index"] == 1.0
    assert agent.attrs(bindings[0])["executable"] is False


def test_repeated_shared_segments_abstain_instead_of_selecting_a_window():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "ambiguous-source-a", "amb-model-a", "amb-task-a",
        [("p", "a0", "a1", "u", 1, 1),
         ("x", "a1", "a2", "u", 4, 2), ("y", "a2", "a3", "u", 5, 3),
         ("x", "a3", "a4", "u", 4, 2), ("y", "a4", "a5", "u", 5, 3)])
    source_b = _procedure_definition(
        agent, "ambiguous-source-b", "amb-model-b", "amb-task-b",
        [("x", "b0", "b1", "u", 4, 2), ("y", "b1", "b2", "u", 5, 3)])
    for procedure, prefix, profiles, states in (
        (source_a, "aa", [(1, 1), (4, 2), (5, 3), (4, 2), (5, 3)],
         ["a0", "a1", "a2", "a3", "a4", "a5"]),
        (source_b, "bb", [(4, 2), (5, 3)], ["b0", "b1", "b2"]),
    ):
        for index, (duration, effort) in enumerate(profiles, start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "effect_duration": float(duration), "required_effort": [float(effort)],
                "intervention_unit": "u", "precondition_state_key": states[index - 1],
                "expected_state_key": states[index],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)
    for _ in range(5):
        agent.s.tick(1000)
    candidates = [candidate for candidate in agent.nodes("ProcedureSegmentCandidate")
                  if agent.attrs(candidate).get("source_pair") ==
                  ("ambiguous-source-a", "ambiguous-source-b")]
    assert len(candidates) == 2
    assert not [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("ambiguous-source-a", "ambiguous-source-b")]


def test_unequal_length_family_generalizes_profiles_with_unique_unit_sequence():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "profile-source-a", "profile-model-a", "profile-task-a",
        [("prepare", "a0", "a1", "prep", 1, 1),
         ("inspect", "a1", "a2", "focus", 2, 1),
         ("finish", "a2", "a3", "finish", 6, 1)])
    source_b = _procedure_definition(
        agent, "profile-source-b", "profile-model-b", "profile-task-b",
        [("open", "b0", "b1", "open", 8, 4),
         ("normalize", "b1", "b2", "normalize", 9, 5),
         ("read", "b2", "b3", "focus", 4, 2),
         ("close", "b3", "b4", "finish", 12, 2),
         ("report", "b4", "b5", "report", 7, 4)])
    for procedure, prefix, profiles, states in (
        (source_a, "pa", [(1, 1), (2, 1), (6, 1)], ["a0", "a1", "a2", "a3"]),
        (source_b, "pb", [(8, 4), (9, 5), (4, 2), (12, 2), (7, 4)],
         ["b0", "b1", "b2", "b3", "b4", "b5"]),
    ):
        for index, (duration, effort) in enumerate(profiles, start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "effect_duration": float(duration), "required_effort": [float(effort)],
                "intervention_unit": ["prep", "focus", "finish"][index - 1]
                if prefix == "pa" else ["open", "normalize", "focus", "finish", "report"][index - 1],
                "precondition_state_key": states[index - 1],
                "expected_state_key": states[index],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)
    for _ in range(5):
        agent.s.tick(1000)

    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("profile-source-a", "profile-source-b")]
    assert len(families) == 1, [agent.attrs(family) for family in
                                agent.nodes("ProcedureProgramFamily")]
    family_attrs = agent.attrs(families[0])
    assert family_attrs["shared_component"] == "verified_contiguous_segment_variable_profile"
    assert family_attrs["step_count"] == 2
    assert family_attrs["source_trace_step_counts"] == (3.0, 5.0)

    _procedure_definition(
        agent, "profile-target", "profile-target-model", "profile-target-task",
        [("begin", "t0", "t1", "other", 1, 1),
         ("inspect", "t1", "t2", "focus", 3, 1.5),
         ("finish", "t2", "t3", "finish", 9, 1.5),
         ("end", "t3", "t4", "tail", 1, 1)])
    for _ in range(4):
        agent.s.tick(1000)
    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") == "profile-target"]
    assert len(bindings) == 1, {key: agent.attrs(families[0]).get(key) for key in
                                ("source_profile_ranges", "source_profile_shape", "program_template")}
    binding = bindings[0]
    assert agent.attrs(binding)["matched_target_start_index"] == 1.0
    assert agent.attrs(binding)["matched_target_step_count"] == 2.0
    assert agent.attrs(binding)["executable"] is False

    _procedure_definition(
        agent, "profile-outside-target", "profile-target-model", "profile-target-task-2",
        [("begin", "u0", "u1", "other", 1, 1),
         ("inspect", "u1", "u2", "focus", 10, 8),
         ("finish", "u2", "u3", "finish", 12, 9),
         ("end", "u3", "u4", "tail", 1, 1)])
    for _ in range(4):
        agent.s.tick(1000)
    assert not [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") ==
                "profile-outside-target"]

    _procedure_definition(
        agent, "profile-wrong-shape-target", "profile-target-model", "profile-target-task-3",
        [("begin", "v0", "v1", "other", 1, 1),
         ("inspect", "v1", "v2", "focus", 3, 1.5),
         ("finish", "v2", "v3", "finish", 6, 1.5),
         ("end", "v3", "v4", "tail", 1, 1)])
    for _ in range(4):
        agent.s.tick(1000)
    wrong_shape_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                            if agent.attrs(binding).get("target_procedure_id") ==
                            "profile-wrong-shape-target"]
    assert not wrong_shape_bindings, [agent.attrs(binding) for binding in wrong_shape_bindings]


def test_ambiguous_variable_profile_overlaps_abstain():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "variable-ambiguous-a", "variable-model-a", "variable-task-a",
        [(f"a{index}", f"a{index}", f"a{index + 1}", "u", duration, effort)
         for index, (duration, effort) in enumerate(
             [(1, 1), (2, 2), (4, 4), (8, 8), (16, 16)])])
    source_b = _procedure_definition(
        agent, "variable-ambiguous-b", "variable-model-b", "variable-task-b",
        [(f"b{index}", f"b{index}", f"b{index + 1}", "u", duration, effort)
         for index, (duration, effort) in enumerate([(3, 3), (6, 6)])])
    for procedure, prefix, profiles, states in (
        (source_a, "va", [(1, 1), (2, 2), (4, 4), (8, 8), (16, 16)],
         [f"a{i}" for i in range(6)]),
        (source_b, "vb", [(3, 3), (6, 6)], [f"b{i}" for i in range(3)]),
    ):
        for index, (duration, effort) in enumerate(profiles, start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "effect_duration": float(duration), "required_effort": [float(effort)],
                "intervention_unit": "u", "precondition_state_key": states[index - 1],
                "expected_state_key": states[index],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)
    for _ in range(5):
        agent.s.tick(1000)
    candidates = [candidate for candidate in agent.nodes("ProcedureProfileSegmentCandidate")
                  if agent.attrs(candidate).get("source_pair") ==
                  ("variable-ambiguous-a", "variable-ambiguous-b")]
    assert len(candidates) == 4
    assert not [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("variable-ambiguous-a", "variable-ambiguous-b")]


def test_longer_unique_segment_supersedes_nested_shorter_overlaps():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "long-source-a", "long-model-a", "long-task-a",
        [("a-prefix", "a0", "a1", "u", 1, 1),
         ("a-core-1", "a1", "a2", "u", 2, 1),
         ("a-core-2", "a2", "a3", "u", 3, 1),
         ("a-core-3", "a3", "a4", "u", 4, 1)])
    source_b = _procedure_definition(
        agent, "long-source-b", "long-model-b", "long-task-b",
        [("b-prefix-1", "b0", "b1", "u", 8, 1),
         ("b-prefix-2", "b1", "b2", "u", 9, 1),
         ("b-core-1", "b2", "b3", "u", 2, 1),
         ("b-core-2", "b3", "b4", "u", 3, 1),
         ("b-core-3", "b4", "b5", "u", 4, 1)])
    for procedure, prefix, profiles, states in (
        (source_a, "la", [(1, 1), (2, 1), (3, 1), (4, 1)],
         [f"a{i}" for i in range(5)]),
        (source_b, "lb", [(8, 1), (9, 1), (2, 1), (3, 1), (4, 1)],
         [f"b{i}" for i in range(6)]),
    ):
        for index, (duration, effort) in enumerate(profiles, start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "effect_duration": float(duration), "required_effort": [float(effort)],
                "intervention_unit": "u", "precondition_state_key": states[index - 1],
                "expected_state_key": states[index],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)
    for _ in range(5):
        agent.s.tick(1000)

    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("long-source-a", "long-source-b")]
    assert len(families) == 1
    assert agent.attrs(families[0])["step_count"] == 3
    assert agent.attrs(families[0])["profile_mode"] == "exact"
    shorter_candidates = [candidate for candidate in agent.nodes("ProcedureSegmentCandidate")
                          if agent.attrs(candidate).get("source_pair") ==
                          ("long-source-a", "long-source-b") and
                          agent.attrs(candidate).get("step_count") == 2]
    assert len(shorter_candidates) == 2

    _procedure_definition(
        agent, "long-target", "long-model-target", "long-task-target",
        [("target-prefix", "t0", "t1", "u", 1, 1),
         ("target-core-1", "t1", "t2", "u", 2, 1),
         ("target-core-2", "t2", "t3", "u", 3, 1),
         ("target-core-3", "t3", "t4", "u", 4, 1),
         ("target-suffix", "t4", "t5", "u", 8, 1)])
    for _ in range(4):
        agent.s.tick(1000)
    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") == "long-target"]
    assert len(bindings) == 1
    assert agent.attrs(bindings[0])["matched_target_step_count"] == 3.0
    assert agent.attrs(bindings[0])["matched_target_start_index"] == 1.0


def test_longer_variable_profile_segment_generalizes_within_source_bounds():
    agent = _procedure_family_agent()
    source_a = _procedure_definition(
        agent, "long-profile-source-a", "long-profile-model-a", "long-profile-task-a",
        [("prepare", "a0", "a1", "u", 1, 1),
         ("probe-a", "a1", "a2", "u", 2, 1),
         ("probe-b", "a2", "a3", "u", 6, 1),
         ("finish", "a3", "a4", "u", 18, 1)])
    source_b = _procedure_definition(
        agent, "long-profile-source-b", "long-profile-model-b", "long-profile-task-b",
        [("open", "b0", "b1", "u", 10, 1),
         ("normalize", "b1", "b2", "u", 11, 1),
         ("read-a", "b2", "b3", "u", 4, 2),
         ("read-b", "b3", "b4", "u", 12, 2),
         ("finish", "b4", "b5", "u", 36, 2)])
    for procedure, prefix, profiles, states in (
        (source_a, "lpa", [(1, 1), (2, 1), (6, 1), (18, 1)],
         [f"a{i}" for i in range(5)]),
        (source_b, "lpb", [(10, 1), (11, 1), (4, 2), (12, 2), (36, 2)],
         [f"b{i}" for i in range(6)]),
    ):
        for index, (duration, effort) in enumerate(profiles, start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "effect_duration": float(duration), "required_effort": [float(effort)],
                "intervention_unit": "u", "precondition_state_key": states[index - 1],
                "expected_state_key": states[index],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)
    for _ in range(5):
        agent.s.tick(1000)

    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("long-profile-source-a", "long-profile-source-b")]
    assert len(families) == 1
    assert agent.attrs(families[0])["step_count"] == 3
    assert agent.attrs(families[0])["profile_mode"] == "generalized"

    _procedure_definition(
        agent, "long-profile-target", "long-profile-target-model", "long-profile-target-task",
        [("start", "t0", "t1", "u", 1, 1),
         ("target-a", "t1", "t2", "u", 2, 1),
         ("target-b", "t2", "t3", "u", 6, 1),
         ("finish", "t3", "t4", "u", 18, 1),
         ("end", "t4", "t5", "u", 50, 1)])
    for _ in range(4):
        agent.s.tick(1000)
    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") == "long-profile-target"]
    assert len(bindings) == 1
    assert agent.attrs(bindings[0])["matched_target_step_count"] == 3.0
    assert agent.attrs(bindings[0])["matched_target_start_index"] == 1.0


def test_four_step_segment_is_found_with_bounded_search_and_supersedes_nested_matches():
    agent = _procedure_family_agent()

    def attach_steps(current_agent, procedure, prefix):
        for index, instruction in enumerate(current_agent.attrs(procedure)["program_term"], start=1):
            step = current_agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "required_effort": instruction[7],
                "intervention_unit": instruction[10],
            })
            current_agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(current_agent, procedure, step)

    common = [
        ("core-check-a", "a1", "x2", "u", 2, 1),
        ("core-check-b", "x2", "x3", "u", 3, 1),
        ("core-check-c", "x3", "x4", "u", 4, 1),
        ("core-finish", "x4", "x5", "u", 5, 1),
    ]
    source_a = _procedure_definition(
        agent, "four-source-a", "four-model-a", "four-task-a",
        [("prefix-a", "a0", "a1", "u", 10, 1), *common,
         ("suffix-a", "x5", "a6", "u", 12, 1)])
    source_b = _procedure_definition(
        agent, "four-source-b", "four-model-b", "four-task-b",
        [("prefix-b0", "b0", "b1", "u", 8, 1),
         ("prefix-b1", "b1", "b2", "u", 9, 1),
         ("core-check-a", "b2", "y3", "u", 2, 1),
         ("core-check-b", "y3", "y4", "u", 3, 1),
         ("core-check-c", "y4", "y5", "u", 4, 1),
         ("core-finish", "y5", "y6", "u", 5, 1),
         ("suffix-b", "y6", "b7", "u", 13, 1)])

    attach_steps(agent, source_a, "4a")
    attach_steps(agent, source_b, "4b")
    for _ in range(8):
        agent.s.tick(1000)

    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("four-source-a", "four-source-b")]
    assert len(families) == 1, [
        {key: agent.attrs(candidate).get(key) for key in
         ("source_pair", "step_count", "source_start_indices", "status", "profile_mode")}
        for candidate in agent.nodes("ProcedureSegmentCandidate")
        if agent.attrs(candidate).get("source_pair") == ("four-source-a", "four-source-b")]
    assert agent.attrs(families[0])["step_count"] == 4
    assert agent.attrs(families[0])["source_trace_step_counts"] == (6, 7)
    assert agent.attrs(families[0])["shared_component"] == "verified_contiguous_segment"

    _procedure_definition(
        agent, "four-target", "four-target-model", "four-target-task",
        [("target-prefix", "t0", "t1", "u", 1, 1),
         ("core-check-a", "t1", "t2", "u", 2, 1),
         ("core-check-b", "t2", "t3", "u", 3, 1),
         ("core-check-c", "t3", "t4", "u", 4, 1),
         ("core-finish", "t4", "t5", "u", 5, 1),
         ("target-suffix", "t5", "t6", "u", 9, 1)])
    for _ in range(5):
        agent.s.tick(1000)
    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") == "four-target"]
    assert len(bindings) == 1
    assert agent.attrs(bindings[0])["matched_target_step_count"] == 4.0
    assert agent.attrs(bindings[0])["matched_target_start_index"] == 1.0

    bounded_agent = _procedure_family_agent(max_segment_search_windows=1)
    bounded_a = _procedure_definition(
        bounded_agent, "bounded-source-a", "bounded-model-a", "bounded-task-a",
        [("prefix-a", "pa0", "pa1", "left-unit", 10, 1),
         ("bound-a", "pa1", "pa2", "u", 2, 1),
         ("bound-b", "pa2", "pa3", "u", 3, 1),
         ("bound-c", "pa3", "pa4", "u", 4, 1),
         ("bound-d", "pa4", "pa5", "u", 5, 1),
         ("suffix-a", "pa5", "pa6", "left-unit", 12, 1)])
    bounded_b = _procedure_definition(
        bounded_agent, "bounded-source-b", "bounded-model-b", "bounded-task-b",
        [("prefix-b", "pb0", "pb1", "right-unit", 11, 1),
         ("bound-a", "pb1", "pb2", "u", 2, 1),
         ("bound-b", "pb2", "pb3", "u", 3, 1),
         ("bound-c", "pb3", "pb4", "u", 4, 1),
         ("bound-d", "pb4", "pb5", "u", 5, 1),
         ("suffix-b0", "pb5", "pb6", "right-unit", 13, 1),
         ("suffix-b1", "pb6", "pb7", "right-unit", 14, 1)])
    attach_steps(bounded_agent, bounded_a, "ba")
    attach_steps(bounded_agent, bounded_b, "bb")
    for _ in range(8):
        bounded_agent.s.tick(1000)
    assert [bounded_agent.attrs(policy)["max_segment_search_windows"]
            for policy in bounded_agent.nodes("ProcessLiftingPolicy")] == [1.0]
    assert not [family for family in bounded_agent.nodes("ProcedureProgramFamily")
                if bounded_agent.attrs(family).get("source_pair") ==
                ("bounded-source-a", "bounded-source-b")]


def _assert_long_segment_reuses_across_domains(segment_length, max_segment_length=None,
                                               grounded_invariant=False):
    agent = _procedure_family_agent(max_segment_length=max_segment_length)
    source_assisted_policy = agent.nodes("ProcessLiftingPolicy")[0]
    assert agent.attrs(source_assisted_policy)[
        "source_assisted_target_qualification_enabled"] == 0.0
    agent.s.set_attr(source_assisted_policy,
                     "source_assisted_target_qualification_enabled", 1.0)
    if not grounded_invariant:
        agent.s.set_attr(source_assisted_policy,
                         "require_shared_capability_invariant_for_transfer", 0.0)

    shared_invariant = None
    if grounded_invariant:
        shared_invariant = agent.s.add_node("CapabilityInvariant", {
            "invariant_id": f"long-segment-{segment_length}-goal",
            "description": "preserve the target task's terminal effect",
        })

    def ground_outcome(procedure, outcome_id, invariant):
        invariant_id = agent.attrs(invariant)["invariant_id"]
        agent.s.set_attr(procedure, "source_goal_outcome_invariant_id", invariant_id)
        agent.s.add_edge(procedure, "implements_capability_invariant", invariant, {})
        outcome = agent.s.add_node("CapabilityOutcome", {
            "outcome_id": outcome_id, "status": "verified",
        })
        agent.s.add_edge(outcome, "preserves_capability_invariant", invariant, {})
        agent.s.add_edge(procedure, "derived_from_capability_outcome", outcome, {})

    def attach_verified_steps(procedure, prefix):
        for index, instruction in enumerate(agent.attrs(procedure)["program_term"], start=1):
            step = agent.s.add_node("ProcedureStep", {
                "step_index": index, "binding_status": "source_local_verified",
                "source_request_id": f"{prefix}-request-{index}",
                "source_receipt_id": f"{prefix}-receipt-{index}",
                "precondition_state_key": instruction[3],
                "expected_state_key": instruction[4],
                "effect_duration": instruction[5], "required_effort": instruction[7],
                "intervention_unit": instruction[10],
            })
            agent.s.add_edge(procedure, "has_procedure_step", step, {})
            _link_verified_source_step(agent, procedure, step)

    shared = [(f"source-a-core-{index}", f"a{index}", f"a{index + 1}", "cell",
               index + 2, 1) for index in range(segment_length)]
    source_a = _procedure_definition(
        agent, f"long-{segment_length}-source-a", f"long-{segment_length}-model-a",
        f"long-{segment_length}-task-a",
        [("prefix-a", "a-start", "a0", "unit-a", 10, 1), *shared,
         ("suffix-a", f"a{segment_length}", "a-goal", "unit-a", 12, 1)])
    source_b_steps = [
        ("prefix-b0", "b-start", "b1", "unit-b", 8, 1),
        ("prefix-b1", "b1", "b0", "unit-b", 9, 1),
        *((f"source-b-core-{index}", "b0" if index == 0 else f"b{index}x",
           f"b{index + 1}x", "cell",
           2 * (index + 2), 1) for index in range(segment_length)),
        ("suffix-b", f"b{segment_length}x", "b-goal", "unit-b", 13, 1),
    ]
    source_b = _procedure_definition(
        agent, f"long-{segment_length}-source-b", f"long-{segment_length}-model-b",
        f"long-{segment_length}-task-b", source_b_steps)
    if grounded_invariant:
        ground_outcome(source_a, f"long-{segment_length}-source-a-outcome",
                       shared_invariant)
        ground_outcome(source_b, f"long-{segment_length}-source-b-outcome",
                       shared_invariant)
    attach_verified_steps(source_a, f"long-{segment_length}-a")
    attach_verified_steps(source_b, f"long-{segment_length}-b")
    for _ in range(12):
        agent.s.tick(1000)

    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                (f"long-{segment_length}-source-a", f"long-{segment_length}-source-b")]
    if max_segment_length is not None and max_segment_length < segment_length:
        capped_nodes = [*agent.nodes("ProcedureSegmentCandidate"),
                        *agent.nodes("ProcedureProfileSegmentCandidate"), *families]
        assert all(agent.attrs(node)["step_count"] <= max_segment_length
                   for node in capped_nodes)
        return
    assert len(families) == 1, [agent.attrs(family) for family in
                                agent.nodes("ProcedureProgramFamily")]
    expected_segment_length = min(segment_length, max_segment_length or segment_length)
    assert agent.attrs(families[0])["step_count"] == expected_segment_length
    assert agent.attrs(families[0])["profile_mode"] == "generalized"
    assert agent.attrs(families[0])["source_trace_step_counts"] == (
        segment_length + 2, segment_length + 3)

    target = _procedure_definition(
        agent, f"long-{segment_length}-target", f"long-{segment_length}-target-model",
        f"long-{segment_length}-target-task",
        [("target-prefix", "t-start", "t0", "unit-t", 1, 1),
         *((f"target-core-{index}", f"t{index}", f"t{index + 1}", "cell",
            1.5 * (index + 2), 1) for index in range(segment_length)),
         ("target-suffix", f"t{segment_length}", "t-goal", "unit-t", 9, 1)])
    if grounded_invariant:
        ground_outcome(target, f"long-{segment_length}-target-outcome",
                       shared_invariant)
    attach_verified_steps(target, f"long-{segment_length}-target")
    for _ in range(8):
        agent.s.tick(1000)

    bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") ==
                f"long-{segment_length}-target"]
    assert len(bindings) == 1
    assert agent.attrs(bindings[0])["status"] == "target_qualified"
    assert agent.attrs(bindings[0])["matched_target_step_count"] == float(
        expected_segment_length)
    assert agent.attrs(bindings[0])["matched_target_start_index"] == 1.0
    if grounded_invariant:
        unrelated_invariant = agent.s.add_node("CapabilityInvariant", {
            "invariant_id": f"long-segment-{segment_length}-unrelated-goal",
            "description": "an unrelated task outcome with the same action profile",
        })
        unrelated_target = _procedure_definition(
            agent, f"long-{segment_length}-unrelated-target",
            f"long-{segment_length}-unrelated-model",
            f"long-{segment_length}-unrelated-task",
            [(f"unrelated-core-{index}", f"u{index}", f"u{index + 1}", "cell",
              1.5 * (index + 2), 1) for index in range(segment_length)])
        ground_outcome(unrelated_target,
                       f"long-{segment_length}-unrelated-outcome", unrelated_invariant)
        attach_verified_steps(unrelated_target,
                              f"long-{segment_length}-unrelated-target")
        for _ in range(8):
            agent.s.tick(1000)
        unrelated_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                              if agent.attrs(binding).get("target_procedure_id") ==
                              f"long-{segment_length}-unrelated-target" and
                              agent.attrs(binding).get("family_id") ==
                              agent.attrs(families[0])["family_id"]]
        assert len(unrelated_bindings) == 1
        assert agent.attrs(unrelated_bindings[0])["status"] == \
            "target_alignment_candidate"
        assert agent.attrs(unrelated_bindings[0]).get("execution_eligible") is not True
        assert agent.s.neighbours(unrelated_bindings[0],
                                  "has_binding_qualification") == []


def test_five_step_segment_reuses_a_longer_causal_program_across_domains():
    _assert_long_segment_reuses_across_domains(5)


def test_six_step_segment_reuses_a_longer_causal_program_across_domains():
    _assert_long_segment_reuses_across_domains(6)


def test_seven_step_segment_reuses_a_longer_causal_program_across_domains():
    _assert_long_segment_reuses_across_domains(7)


def test_eight_step_segment_reuses_a_longer_causal_program_across_domains():
    _assert_long_segment_reuses_across_domains(8)


def test_configured_segment_cap_limits_newly_available_longer_families():
    _assert_long_segment_reuses_across_domains(7, max_segment_length=6)


def test_seven_step_label_blind_transfer_requires_shared_typed_outcome():
    _assert_long_segment_reuses_across_domains(7, grounded_invariant=True)


def test_failed_transferred_branch_revokes_only_branch_binding_and_preserves_parent():
    agent = _procedure_family_agent()
    target = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "archive-target", "version_id": "archive-target:v1",
        "revision_kind": "expand_guarded_recovery_branch",
        "recovery_branch_step_index": 0,
    })
    sibling_target = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "record-target", "version_id": "record-target:v1",
        "revision_kind": "expand_guarded_recovery_branch",
        "recovery_branch_step_index": 0,
    })
    family = agent.s.add_node("ProcedureBranchProgramFamily", {
        "family_id": "shared-recovery-family", "status": "active",
        "source_models": ("cell-source", "record-source"),
    })
    agent.s.add_edge(agent.ag, "has_procedure_branch_program_family", family, {})
    main_binding = agent.s.add_node("ProcedureProgramBinding", {
        "binding_id": "archive-main-binding", "status": "target_qualified",
        "execution_eligible": True, "executable": True,
    })
    main_qualification = agent.s.add_node("ProcedureBindingQualification", {
        "qualification_id": "archive-main-qualification", "status": "qualified",
    })
    agent.s.add_edge(main_binding, "has_target_procedure", target, {})
    agent.s.add_edge(main_binding, "has_binding_qualification", main_qualification, {})
    branch_binding = agent.s.add_node("ProcedureBranchProgramBinding", {
        "binding_id": "archive-branch-binding", "status": "target_qualified",
        "binding_status": "target_qualified", "execution_eligible": True,
        "executable": True, "target_procedure_id": "archive-target",
    })
    sibling_branch_binding = agent.s.add_node("ProcedureBranchProgramBinding", {
        "binding_id": "record-branch-binding", "status": "target_qualified",
        "binding_status": "target_qualified", "execution_eligible": True,
        "executable": True, "target_procedure_id": "record-target",
    })
    agent.s.add_edge(branch_binding, "qualifies_branch_family", family, {})
    agent.s.add_edge(sibling_branch_binding, "qualifies_branch_family", family, {})
    agent.s.add_edge(branch_binding, "has_target_procedure", target, {})
    agent.s.add_edge(sibling_branch_binding, "has_target_procedure", sibling_target, {})
    agent.s.add_edge(agent.ag, "has_procedure_branch_program_binding", branch_binding, {})
    agent.s.add_edge(agent.ag, "has_procedure_branch_program_binding",
                     sibling_branch_binding, {})
    call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "archive-branch-failure", "status": "running",
    })
    invocation = agent.s.add_node("ProcedureExecutionInvocation", {
        "invocation_id": "archive-branch-failure-invocation", "status": "active",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", call, {})
    agent.s.add_edge(call, "has_procedure_execution", invocation, {})
    agent.s.add_edge(invocation, "executes_target_procedure", target, {})
    agent.s.add_edge(invocation, "uses_procedure_binding", main_binding, {})
    agent.s.add_edge(call, "calls_through_binding", main_binding, {})
    action = agent.s.add_node("ActionRequest", {
        "request_id": "archive-recovery-request", "status": "emitted",
        "candidate_provenance": "procedure_binding", "procedure_branch": True,
        "action_key": "recover_archive", "sink_route": "archive:recover",
        "source_epoch": 41.0, "sink_receipt_id": "archive-recovery-receipt",
        "expected_state_key": "archive-ready",
    })
    authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": "archive-recovery-request",
        "action_key": "recover_archive", "sink_route": "archive:recover",
        "source_epoch": 41.0,
    })
    observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": "archive-recovery-request",
        "sink_receipt_id": "archive-recovery-receipt", "source_epoch": 41.0,
        "observed_state_key": "archive-still-blocked",
    })
    for edge, node in (("has_action_authorization", authorization),
                       ("has_procedure_action_observation", observation)):
        agent.s.add_edge(action, edge, node, {})
    agent.s.add_edge(call, "has_action_request", action, {})
    agent.s.add_edge(invocation, "has_pending_action", action, {})

    for _ in range(4):
        agent.s.tick(1000)

    assert agent.attrs(call)["status"] == "failed_verified_effect_mismatch"
    assert agent.attrs(invocation)["status"] == "halted"
    assert agent.attrs(main_binding)["status"] == "target_qualified"
    assert agent.attrs(main_qualification)["status"] == "qualified"
    assert agent.attrs(branch_binding)["status"] == "revoked_verified_failure"
    assert agent.attrs(branch_binding)["execution_eligible"] is False
    assert agent.attrs(branch_binding)["revocation_receipt_id"] == \
        "archive-recovery-receipt"
    assert agent.attrs(branch_binding)["revocation_reason"] == \
        "receipt_verified_branch_effect_mismatch"
    assert agent.attrs(sibling_branch_binding)["status"] == "target_qualified"
    assert agent.attrs(sibling_branch_binding)["execution_eligible"] is True
    assert agent.attrs(family)["status"] == "active"


def test_procedure_family_requires_distinct_models_and_matching_arity():
    same_model = _procedure_family_agent()
    _procedure_definition(same_model, "a", "one-model", "task-a",
                         [("probe", "start", "middle", "metre"),
                          ("finish", "middle", "found", "metre")])
    _procedure_definition(same_model, "b", "one-model", "task-b",
                         [("read", "begin", "next", "index"),
                          ("finish", "next", "found", "index")])
    for _ in range(3):
        same_model.s.tick(1000)
    assert not same_model.nodes("ProcedureProgramFamily")

    mismatched = _procedure_family_agent()
    _procedure_definition(mismatched, "a", "model-a", "task-a",
                         [("probe", "start", "found", "metre")])
    _procedure_definition(mismatched, "b", "model-b", "task-b",
                         [("read", "begin", "found", "index"),
                          ("verify", "found", "done", "index")])
    for _ in range(3):
        mismatched.s.tick(1000)
    assert not mismatched.nodes("ProcedureProgramFamily")

    broken_feedback = _procedure_family_agent()
    _procedure_definition(broken_feedback, "a", "model-a", "task-a",
                         [("probe", "start", "middle", "metre"),
                          ("probe", "unrelated-input", "found", "metre")])
    _procedure_definition(broken_feedback, "b", "model-b", "task-b",
                         [("read", "begin", "next", "index"),
                          ("read", "next", "record", "index")])
    for _ in range(3):
        broken_feedback.s.tick(1000)
    assert not broken_feedback.nodes("ProcedureProgramFamily")


def test_verified_third_domain_binding_qualifies_and_starts_parent_requested_call():
    agent = _procedure_family_agent()
    _procedure_definition(agent, "spatial-bracket", "spatial-model", "spatial-task",
                         [("probe_space", "space-start", "space-left", "joule"),
                          ("probe_space", "space-left", "reach_target", "joule")])
    _procedure_definition(agent, "record-bracket", "records-model", "records-task",
                         [("read_record", "records-start", "records-lower", "joule"),
                          ("read_record", "records-lower", "find_record", "joule")])
    for _ in range(3):
        agent.s.tick(1000)
    assert len(agent.nodes("ProcedureProgramFamily")) == 1

    _procedure_definition(agent, "broken-feedback-target", "third-model", "bad-task",
                         [("inspect_cell", "cells-start", "cells-lower", "joule"),
                          ("locate_cell", "unrelated-input", "locate_item", "joule")])
    for _ in range(3):
        agent.s.tick(1000)
    assert not [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") ==
                "broken-feedback-target"]

    _procedure_definition(agent, "third-domain-bracket", "third-model", "third-task",
                         [("inspect_cell", "cells-start", "cells-lower", "joule"),
                          ("locate_cell", "cells-lower", "locate_item", "joule")])
    for _ in range(3):
        agent.s.tick(1000)

    bindings = agent.nodes("ProcedureProgramBinding")
    binding = next(node for node in bindings
                   if agent.attrs(node).get("target_procedure_id") == "third-domain-bracket"
                   and agent.attrs(node).get("family_id") ==
                   "procedure-family:spatial-bracket:record-bracket")
    attrs = agent.attrs(binding)
    assert attrs["status"] == "target_alignment_candidate"
    assert attrs["binding_status"] == "target_history_verified"
    assert attrs["target_model_id"] == "third-model"
    assert attrs["executable"] is False
    assert attrs["target_independent_qualification_required"] is True
    assert attrs["target_alignment_witness"]
    assert attrs["target_role_program_term"] == agent.attrs(
        agent.s.neighbours(binding, "has_target_procedure")[0])["role_program_term"]
    assert len(agent.s.neighbours(binding, "binds_procedure_family")) == 1
    assert len(agent.s.neighbours(binding, "has_target_procedure")) == 1
    assert attrs["executable"] is False

    _procedure_definition(agent, "same-task-repeat", "third-model", "third-task",
                         [("inspect_cell", "new-start", "new-lower", "joule"),
                          ("locate_cell", "new-lower", "new-found", "joule")])
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.attrs(binding)["executable"] is False

    _procedure_definition(agent, "independent-task-repeat", "third-model", "fourth-task",
                         [("inspect_cell", "other-start", "other-lower", "joule"),
                          ("locate_cell", "other-lower", "other-found", "joule")])
    for _ in range(4):
        agent.s.tick(1000)
    qualified = agent.attrs(binding)
    assert qualified["status"] == "target_qualified"
    assert qualified["binding_status"] == "independently_qualified"
    assert qualified["target_independent_qualification_required"] is False
    assert qualified["executable"] is True
    assert qualified["execution_eligible"] is True
    qualifications = agent.s.neighbours(binding, "has_binding_qualification")
    assert len(qualifications) == 1
    assert agent.attrs(qualifications[0])["receipt_verified_history_count"] == 2
    assert len(set(agent.attrs(qualifications[0])["target_task_pair"])) == 2

    reflex = agent.s.add_node("Reflex", {
        "name": "inspect_cell", "response": "procedure_sink:inspect_cell",
    })
    agent.s.add_edge(agent.ag, "has_reflex", reflex, {})
    unresolved_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call-unresolved-successor", "status": "pending",
        "source_epoch": 8.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", unresolved_call, {})
    agent.s.add_edge(unresolved_call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    unresolved_action = agent.s.neighbours(unresolved_call, "has_action_request")[0]
    unresolved_attrs = agent.attrs(unresolved_action)
    agent.s.set_attr(unresolved_action, "status", "emitted")
    agent.s.set_attr(unresolved_action, "sink_receipt_id", "unresolved-step-receipt")
    unresolved_authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": unresolved_attrs["request_id"],
        "action_key": "inspect_cell", "sink_route": "procedure_sink:inspect_cell",
        "source_epoch": 8.0,
    })
    unresolved_observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": unresolved_attrs["request_id"],
        "sink_receipt_id": "unresolved-step-receipt", "source_epoch": 8.0,
        "observed_state_key": "cells-lower",
    })
    agent.s.add_edge(unresolved_action, "has_action_authorization", unresolved_authorization, {})
    agent.s.add_edge(unresolved_action, "has_procedure_action_observation", unresolved_observation, {})
    for _ in range(3):
        agent.s.tick(1000)
    unresolved_invocation = agent.s.neighbours(unresolved_call, "has_procedure_execution")[0]
    assert agent.attrs(unresolved_call)["status"] == "halted_unresolved_successor"
    assert agent.attrs(unresolved_invocation)["status"] == "halted"
    assert len(agent.s.neighbours(unresolved_call, "has_action_request")) == 1
    assert unresolved_action not in agent.s.neighbours(agent.ag, "has_action_request")

    next_reflex = agent.s.add_node("Reflex", {
        "name": "locate_cell", "response": "procedure_sink:locate_cell",
    })
    agent.s.add_edge(agent.ag, "has_reflex", next_reflex, {})
    call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call", "status": "pending",
        "source_epoch": 9.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", call, {})
    agent.s.add_edge(call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)

    assert agent.attrs(call)["status"] == "running"
    invocation = agent.s.neighbours(call, "has_procedure_execution")[0]
    assert agent.attrs(invocation)["status"] == "active"
    first_actions = agent.s.neighbours(call, "has_action_request")
    assert len(first_actions) == 1
    first_action = first_actions[0]
    action_attrs = agent.attrs(first_action)
    assert action_attrs["action_key"] == "inspect_cell"
    assert action_attrs["expected_state_key"] == "cells-lower"
    assert action_attrs["sink_route"] == "procedure_sink:inspect_cell"
    assert action_attrs["candidate_provenance"] == "procedure_binding"
    assert agent.attrs(invocation)["current_step_index"] == 0

    # A verified observation alone cannot move the call cursor; the native
    # dispatch receipt must have a matching consumed authorization as well.
    agent.s.set_attr(first_action, "status", "emitted")
    agent.s.set_attr(first_action, "sink_receipt_id", "procedure-receipt-0")
    observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": action_attrs["request_id"],
        "sink_receipt_id": "procedure-receipt-0", "source_epoch": 9.0,
        "observed_state_key": "cells-lower",
    })
    agent.s.add_edge(first_action, "has_procedure_action_observation", observation, {})
    wrong_authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": "wrong-request",
        "action_key": "inspect_cell", "sink_route": "procedure_sink:inspect_cell",
        "source_epoch": 9.0,
    })
    agent.s.add_edge(first_action, "has_action_authorization", wrong_authorization, {})
    for _ in range(3):
        agent.s.tick(1000)
    assert len(agent.s.neighbours(call, "has_action_request")) == 1
    assert agent.attrs(invocation)["current_step_index"] == 0

    authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": action_attrs["request_id"],
        "action_key": "inspect_cell", "sink_route": "procedure_sink:inspect_cell",
        "source_epoch": 9.0,
    })
    agent.s.add_edge(first_action, "has_action_authorization", authorization, {})
    for _ in range(3):
        agent.s.tick(1000)
    actions = agent.s.neighbours(call, "has_action_request")
    assert len(actions) == 2
    second_action = actions[1]
    assert agent.attrs(second_action)["action_key"] == "locate_cell"
    assert agent.attrs(second_action)["expected_state_key"] == "locate_item"
    assert agent.attrs(second_action)["procedure_step_index"] == 1
    assert agent.attrs(invocation)["current_step_index"] == 1

    second_attrs = agent.attrs(second_action)
    agent.s.set_attr(second_action, "status", "emitted")
    agent.s.set_attr(second_action, "sink_receipt_id", "procedure-receipt-1")
    terminal_authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": second_attrs["request_id"],
        "action_key": "locate_cell", "sink_route": "procedure_sink:locate_cell",
        "source_epoch": 9.0,
    })
    terminal_observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": second_attrs["request_id"],
        "sink_receipt_id": "procedure-receipt-1", "source_epoch": 9.0,
        "observed_state_key": "locate_item",
    })
    agent.s.add_edge(second_action, "has_action_authorization", terminal_authorization, {})
    agent.s.add_edge(second_action, "has_procedure_action_observation", terminal_observation, {})
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.attrs(call)["status"] == "completed"
    assert agent.attrs(call)["completion_receipt_id"] == "procedure-receipt-1"
    assert agent.attrs(invocation)["status"] == "completed"
    assert agent.attrs(invocation)["verified_step_count"] == 2
    assert agent.s.neighbours(invocation, "has_pending_action") == []

    failed_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call-failed", "status": "pending",
        "source_epoch": 10.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item", "task_context_id": "cell-context-a",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", failed_call, {})
    agent.s.add_edge(failed_call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    failed_invocation = agent.s.neighbours(failed_call, "has_procedure_execution")[0]
    failed_action = agent.s.neighbours(failed_call, "has_action_request")[0]
    failed_attrs = agent.attrs(failed_action)
    # Both invocations were already active before the first receipt-verified
    # failure revoked this binding; their independent receipts remain usable
    # as historical evidence for the offline counterexample proposal.
    second_failed_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call-failed-repeat", "status": "pending",
        "source_epoch": 13.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item", "task_context_id": "cell-context-b",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", second_failed_call, {})
    agent.s.add_edge(second_failed_call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    second_failed_action = agent.s.neighbours(second_failed_call, "has_action_request")[0]
    second_failed_attrs = agent.attrs(second_failed_action)
    sibling_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call-sibling-cancel", "status": "pending",
        "source_epoch": 14.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item", "task_context_id": "cell-context-c",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", sibling_call, {})
    agent.s.add_edge(sibling_call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    sibling_invocation = agent.s.neighbours(sibling_call, "has_procedure_execution")[0]
    sibling_action = agent.s.neighbours(sibling_call, "has_action_request")[0]
    assert agent.attrs(sibling_action)["status"] == "selected"
    agent.s.set_attr(second_failed_action, "status", "emitted")
    agent.s.set_attr(second_failed_action, "sink_receipt_id", "procedure-receipt-wrong-effect-repeat")
    second_failed_authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": second_failed_attrs["request_id"],
        "action_key": "inspect_cell", "sink_route": "procedure_sink:inspect_cell",
        "source_epoch": 13.0,
    })
    second_failed_observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": second_failed_attrs["request_id"],
        "sink_receipt_id": "procedure-receipt-wrong-effect-repeat", "source_epoch": 13.0,
        "observed_state_key": "unexpected-state",
    })
    agent.s.add_edge(second_failed_action, "has_action_authorization", second_failed_authorization, {})
    agent.s.add_edge(second_failed_action, "has_procedure_action_observation", second_failed_observation, {})
    agent.s.set_attr(failed_action, "status", "emitted")
    agent.s.set_attr(failed_action, "sink_receipt_id", "procedure-receipt-wrong-effect")
    failed_authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": failed_attrs["request_id"],
        "action_key": "inspect_cell", "sink_route": "procedure_sink:inspect_cell",
        "source_epoch": 10.0,
    })
    failed_observation = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": failed_attrs["request_id"],
        "sink_receipt_id": "procedure-receipt-wrong-effect", "source_epoch": 10.0,
        "observed_state_key": "unexpected-state",
    })
    agent.s.add_edge(failed_action, "has_action_authorization", failed_authorization, {})
    agent.s.add_edge(failed_action, "has_procedure_action_observation", failed_observation, {})
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.attrs(failed_call)["status"] == "failed_verified_effect_mismatch"
    assert agent.attrs(failed_call)["residual_step_index"] == 0
    assert agent.attrs(failed_call)["residual_action_key"] == "inspect_cell"
    assert agent.attrs(failed_call)["expected_state_key"] == "cells-lower"
    assert agent.attrs(failed_call)["last_verified_state_key"] == "unexpected-state"
    assert agent.attrs(failed_invocation)["status"] == "halted"
    assert agent.attrs(failed_invocation)["current_step_index"] == 0
    assert len(agent.s.neighbours(failed_call, "has_action_request")) == 1
    assert failed_action not in agent.s.neighbours(agent.ag, "has_action_request")
    assert agent.attrs(binding)["status"] == "revoked_verified_failure"
    assert agent.attrs(binding)["execution_eligible"] is False
    assert agent.attrs(qualifications[0])["status"] == "revoked_verified_failure"
    assert agent.attrs(sibling_call)["status"] == "cancelled_revoked_binding"
    assert agent.attrs(sibling_invocation)["status"] == "halted_revoked_binding"
    assert agent.attrs(sibling_action)["status"] == "cancelled_revoked_binding"
    assert sibling_action not in agent.s.neighbours(agent.ag, "has_action_request")
    assert agent.s.neighbours(sibling_invocation, "has_pending_action") == []
    revoked_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-call-after-revocation", "status": "pending",
        "source_epoch": 11.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", revoked_call, {})
    agent.s.add_edge(revoked_call, "calls_through_binding", binding, {})
    for _ in range(2):
        agent.s.tick(1000)
    assert agent.attrs(revoked_call)["status"] == "rejected_revoked_binding"
    assert agent.s.neighbours(revoked_call, "has_action_request") == []
    assert agent.attrs(second_failed_call)["status"] == "failed_verified_effect_mismatch"
    assert len(agent.s.nodes("ProcedureRevisionProposal")) == 1
    failure_reports = [report for report in agent.nodes("ProcedureFailureReport")
                       if agent.attrs(report).get("call_id") ==
                       "third-domain-parent-call-failed"]
    assert len(failure_reports) == 1
    failure_report = agent.attrs(failure_reports[0])
    assert failure_report["status"] == "verified_effect_mismatch_residual"
    assert failure_report["residual_step_index"] == 0
    assert failure_report["last_verified_state_key"] == "unexpected-state"
    assert failure_report["failure_receipt_id"] == "procedure-receipt-wrong-effect"
    assert failure_report["recovery_owner"] == "higher_order_planner"
    assert failure_report["executable"] is False

    for _ in range(4):
        agent.s.tick(1000)
    assert agent.attrs(second_failed_call)["status"] == "failed_verified_effect_mismatch"
    assert len([report for report in agent.nodes("ProcedureFailureReport")
                if agent.attrs(report).get("call_id") ==
                "third-domain-parent-call-failed-repeat"]) == 1
    proposals = agent.s.nodes("ProcedureRevisionProposal")
    assert len(proposals) == 1
    proposal_attrs = agent.attrs(proposals[0])
    assert proposal_attrs["revision_kind"] == "expand_guarded_recovery_branch"
    assert proposal_attrs["status"] == "unassessed_counterexample_candidate"
    assert proposal_attrs["step_index"] == 0
    assert proposal_attrs["counterexample_state_key"] == "unexpected-state"
    assert proposal_attrs["task_context_pair"] == ("cell-context-a", "cell-context-b")
    assert proposal_attrs["failure_receipt_pair"] == (
        "procedure-receipt-wrong-effect", "procedure-receipt-wrong-effect-repeat")
    assert proposal_attrs["executable"] is False

    expansion_step = ("step", 0, "recover_cell", "unexpected-state", "cells-lower",
                      1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell")
    # This graph-rule fixture supplies the planner result directly. The
    # native integration test exercises planner search and proposal linkage.
    recovery_start = agent.s.add_node("CognitionPlanState", {
        "state_key": "unexpected-state"})
    recovery_goal = agent.s.add_node("CognitionPlanState", {
        "state_key": "cells-lower"})
    recovery_request = agent.s.add_node("CognitionPlanRequest", {
        "request_id": "guarded-expansion-recovery-plan", "status": "solved"})
    recovery_candidate = agent.s.add_node("ImaginedPlanCandidate", {
        "path_identity": "guarded-expansion-recovery-path",
        "first_action_key": "recover_cell"})
    recovery_arrival = agent.s.add_node("CognitionPlanPathArrival", {
        "path_kind": "step", "path_program": [expansion_step]})
    agent.s.add_edge(recovery_candidate, "has_terminal_path_arrival", recovery_arrival, {})
    agent.s.add_edge(agent.ag, "has_cognition_plan_request", recovery_request, {})
    agent.s.add_edge(recovery_request, "has_start_state", recovery_start, {})
    agent.s.add_edge(recovery_request, "has_goal_state", recovery_goal, {})
    agent.s.add_edge(recovery_request, "has_imagined_plan_candidate", recovery_candidate, {})
    agent.s.add_edge(proposals[0], "has_recovery_plan_request", recovery_request, {})
    agent.s.add_edge(proposals[0], "has_recovery_plan_candidate", recovery_candidate, {})
    for key, value in {
        "recovery_plan_status": "solved",
        "recovery_plan_request_id": "guarded-expansion-recovery-plan",
        "recovery_plan_candidate_id": "guarded-expansion-recovery-path",
        "planned_recovery_action_key": "recover_cell",
    }.items():
        agent.s.set_attr(proposals[0], key, value)
    expansion_evaluation = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "guarded-expansion-heldout-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("recovery-context-a", "recovery-context-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "unexpected-state",
        "recovery_branch_program_term": [expansion_step],
    })
    agent.s.add_edge(proposals[0], "has_revision_evaluation", expansion_evaluation, {})
    # Promotion requires a complete receipt-linked branch trace for each
    # held-out context, not only a passing summary on the evaluation node.
    for suffix, context_id, epoch in (("a", "recovery-context-a", 31.0),
                                     ("b", "recovery-context-b", 32.0)):
        request_id = f"guarded-expansion-branch-request-{suffix}"
        receipt_id = f"guarded-expansion-branch-receipt-{suffix}"
        route = "native:recover-cell"
        action = agent.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": request_id,
            "task_context_id": context_id,
            "action_key": "recover_cell", "sink_route": route,
            "source_epoch": epoch, "sink_receipt_id": receipt_id,
            "precondition_state_key": "unexpected-state",
            "expected_state_key": "cells-lower",
        })
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": "recover_cell", "sink_route": route,
            "source_epoch": epoch,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": epoch,
            "observed_state_key": "cells-lower",
        })
        evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"guarded-expansion-step-evidence-{suffix}",
            "procedure_version_id":
                f"{agent.attrs(proposals[0])['proposal_id']}:held-out:v1",
            "revision_step_index": 0, "branch_program_index": 0,
            "evidence_role": "recovery_branch",
            "task_context_id": context_id,
            "status": "receipt_verified_step_success",
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        agent.s.add_edge(expansion_evaluation, "has_revision_step_evidence", evidence, {})
        agent.s.add_edge(evidence, "has_step_action_request", action, {})

    # Multi-step planner routes are materialized as inert branch programs.
    # Promotion remains gated until every branch step has held-out receipts.
    multi_proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": "guarded-expansion-multi-step",
        "revision_kind": "expand_guarded_recovery_branch",
        "status": "unassessed_counterexample_candidate",
        "parent_procedure_id": "third-domain-bracket",
        "counterexample_state_key": "unexpected-state",
        "expected_state_key": "cells-lower", "step_index": 0,
        "planned_recovery_action_key": "recover_cell",
        "recovery_plan_status": "solved",
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", multi_proposal, {})
    target_definition = next(node for node in agent.nodes("ProcedureDefinition")
                             if agent.attrs(node).get("procedure_id") ==
                             "third-domain-bracket")
    agent.s.add_edge(multi_proposal, "revises_target_procedure", target_definition, {})
    multi_start = agent.s.add_node("CognitionPlanState", {
        "state_key": "unexpected-state"})
    multi_goal = agent.s.add_node("CognitionPlanState", {"state_key": "cells-lower"})
    multi_request = agent.s.add_node("CognitionPlanRequest", {
        "request_id": "guarded-expansion-multi-step-plan", "status": "solved",
        "model_id": "cell-model", "model_epoch": 1.0,
    })
    multi_candidate = agent.s.add_node("ImaginedPlanCandidate", {
        "path_identity": "guarded-expansion-multi-step-path",
        "first_action_key": "recover_cell",
    })
    multi_program = [
        ("step", 0, "recover_cell", "unexpected-state", "recovery-mid",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ("step", 1, "confirm_cell", "recovery-mid", "cells-lower",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
    ]
    multi_arrival = agent.s.add_node("CognitionPlanPathArrival", {
        "path_kind": "step", "path_program": multi_program,
    })
    terminal_transition = agent.s.add_node("CognitionPlanTransition", {
        "action_key": "confirm_cell", "model_id": "cell-model", "model_epoch": 1.0,
        "source_state_key": "recovery-mid", "future_manifold_duration": 1.0,
        "future_manifold_values": [[0.0]], "future_manifold_effort": [1.0],
        "future_manifold_times": [[0.0]], "future_manifold_widths": [1.0],
        "intervention_unit": "cell",
    })
    for source, edge, destination in (
            (agent.ag, "has_cognition_plan_request", multi_request),
            (multi_request, "has_start_state", multi_start),
            (multi_request, "has_goal_state", multi_goal),
            (multi_request, "has_imagined_plan_candidate", multi_candidate),
            (multi_candidate, "has_terminal_path_arrival", multi_arrival),
            (multi_arrival, "via_transition", terminal_transition),
            (multi_proposal, "has_recovery_plan_request", multi_request),
            (multi_proposal, "has_recovery_plan_candidate", multi_candidate)):
        agent.s.add_edge(source, edge, destination, {})

    multi_evaluation = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "guarded-expansion-multi-step-heldout",
        "status": "held_out_evaluation_passed", "held_out_case_count": 2,
        "recovery_branch_dispatch_count": 2,
        "evidence_origin": "native_g3_held_out_execution",
        "transfer_partition_role": "target_held_out",
        "receipt_verified_history_count": 2,
        "target_context_pair": ("baseline-context", "multi-context-a", "multi-context-b"),
        "all_receipts_verified": True, "coverage_preserved": True,
        "constraints_preserved": True, "regression_count": 0,
        "false_activation_count": 0, "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "unexpected-state",
        "recovery_branch_program_term": multi_program,
    })
    agent.s.add_edge(multi_proposal, "has_revision_evaluation", multi_evaluation, {})

    def add_multi_branch_evidence(step_index, suffix, context_id, epoch):
        step = multi_program[step_index]
        request_id = f"multi-branch-request-{step_index}-{suffix}"
        receipt_id = f"multi-branch-receipt-{step_index}-{suffix}"
        route = f"native:{step[2]}"
        action = agent.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": request_id,
            "task_context_id": context_id,
            "action_key": step[2], "sink_route": route,
            "source_epoch": epoch, "sink_receipt_id": receipt_id,
            "precondition_state_key": step[3], "expected_state_key": step[4],
        })
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id,
            "action_key": step[2], "sink_route": route, "source_epoch": epoch,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "sink_receipt_id": receipt_id, "source_epoch": epoch,
            "observed_state_key": step[4],
        })
        evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
            "evidence_id": f"multi-branch-evidence-{step_index}-{suffix}",
            "procedure_version_id": "guarded-expansion-multi-step:held-out:v1",
            "revision_step_index": 0, "branch_program_index": step_index,
            "evidence_role": "recovery_branch", "task_context_id": context_id,
            "status": "receipt_verified_step_success",
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        agent.s.add_edge(multi_evaluation, "has_revision_step_evidence", evidence, {})
        agent.s.add_edge(evidence, "has_step_action_request", action, {})
        return action

    add_multi_branch_evidence(0, "a", "multi-context-a", 41.0)
    add_multi_branch_evidence(0, "b", "multi-context-b", 42.0)
    add_multi_branch_evidence(1, "a", "multi-context-a", 43.0)

    for _ in range(5):
        agent.s.tick(1000)
    expanded_versions = agent.s.neighbours(proposals[0], "produced_revision")
    planned_candidates = [node for node in expanded_versions
                          if agent.attrs(node).get("version_id") ==
                          f"{agent.attrs(proposals[0])['proposal_id']}:planned-candidate:v1"]
    promoted_versions = [node for node in expanded_versions
                         if agent.attrs(node).get("evidence_status") ==
                         "revision_held_out_receipts_verified"]
    assert planned_candidates == []  # The single-step plan fixture has no transition record.
    multi_candidates = [node for node in agent.s.neighbours(
        multi_proposal, "produced_revision")
                        if agent.attrs(node).get("version_id") ==
                        "guarded-expansion-multi-step:planned-candidate:v1"]
    assert len(multi_candidates) == 1
    assert agent.attrs(multi_candidates[0])["recovery_branch_program_term"] == multi_program
    assert agent.attrs(multi_candidates[0])["executable"] is False
    assert not [node for node in agent.s.neighbours(multi_proposal, "produced_revision")
                if agent.attrs(node).get("evidence_status") ==
                "revision_held_out_receipts_verified"]
    # One missing step/context receipt must keep the wider revision inert.
    final_branch_action = add_multi_branch_evidence(
        1, "b", "multi-context-b", 44.0)
    agent.s.set_attr(final_branch_action, "task_context_id",
                     "misattributed-multi-context")
    for _ in range(3):
        agent.s.tick(1000)
    assert not [node for node in agent.s.neighbours(multi_proposal, "produced_revision")
                if agent.attrs(node).get("evidence_status") ==
                "revision_held_out_receipts_verified"]
    agent.s.set_attr(final_branch_action, "task_context_id", "multi-context-b")
    for _ in range(3):
        agent.s.tick(1000)
    promoted_multi_versions = [node for node in agent.s.neighbours(
        multi_proposal, "produced_revision")
        if agent.attrs(node).get("evidence_status") ==
        "revision_held_out_receipts_verified"]
    assert len(promoted_multi_versions) == 1
    assert agent.attrs(promoted_multi_versions[0])["recovery_branch_program_term"] == \
        multi_program
    promoted_multi_steps = agent.s.neighbours(
        promoted_multi_versions[0], "has_recovery_branch_step")
    assert {agent.attrs(step)["branch_step_index"] for step in promoted_multi_steps} == {0, 1}
    assert {agent.attrs(step)["operation_key"] for step in promoted_multi_steps} == {
        "recover_cell", "confirm_cell"}
    assert len(promoted_versions) == 1
    expanded_attrs = agent.attrs(promoted_versions[0])
    assert expanded_attrs["revision_kind"] == "expand_guarded_recovery_branch"
    assert expanded_attrs["recovery_branch_guard_state"] == "unexpected-state"
    assert expanded_attrs["recovery_branch_program_term"] == [expansion_step]
    assert expanded_attrs["executable"] is False
    expanded_bindings = [node for node in agent.nodes("ProcedureProgramBinding")
                         if agent.attrs(node).get("binding_status") ==
                         "revised_version_qualified" and
                         agent.attrs(node).get("target_procedure_id") ==
                         expanded_attrs["procedure_id"]]
    assert len(expanded_bindings) == 1

    _procedure_definition(agent, "expansion-family-source-space", "space-model",
                         "space-source-task",
                         [("probe_space", "space-start", "space-mid", "joule"),
                          ("finish_space", "space-mid", "space-goal", "joule")])
    _procedure_definition(agent, "expansion-family-source-records", "records-model",
                         "records-source-task",
                         [("read_record", "record-start", "record-mid", "joule"),
                          ("finish_record", "record-mid", "record-goal", "joule")])
    _procedure_definition(agent, "expansion-target-independent-history", "third-model",
                         "cell-independent-task",
                         [("inspect_cell", "other-start", "other-mid", "joule"),
                          ("locate_cell", "other-mid", "other-goal", "joule")])
    _procedure_definition(agent, "expansion-other-domain-source", "other-domain",
                         "other-domain-source-task",
                         [("probe_other", "other-domain-start", "other-domain-mid", "joule"),
                          ("finish_other", "other-domain-mid", "other-domain-goal", "joule")])
    for _ in range(6):
        agent.s.tick(1000)
    expansion_family = next(family for family in agent.nodes("ProcedureProgramFamily")
                            if set(agent.attrs(family).get("source_models", ())) ==
                            {"space-model", "records-model"})
    expansion_family_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                                 if agent.attrs(binding).get("family_id") ==
                                 agent.attrs(expansion_family)["family_id"] and
                                 agent.attrs(binding).get("target_procedure_id") ==
                                 expanded_attrs["procedure_id"]]
    assert len(expansion_family_bindings) == 1
    expansion_family_binding = expansion_family_bindings[0]
    assert agent.attrs(expansion_family_binding)["status"] == "target_qualified"
    assert agent.attrs(expansion_family_binding)["execution_eligible"] is True
    assert agent.attrs(expansion_family_binding)["target_procedure_id"] == \
        expanded_attrs["procedure_id"]
    expanded_source_families = [family for family in agent.nodes("ProcedureProgramFamily")
                                if set(agent.attrs(family).get("source_models", ())) ==
                                {"third-model", "other-domain"} and
                                {agent.attrs(source).get("procedure_id") for source in
                                 agent.s.neighbours(family, "has_source_procedure")} == {
                                     "expansion-target-independent-history",
                                     "expansion-other-domain-source"}]
    assert len(expanded_source_families) == 1
    expanded_source_family_attrs = agent.attrs(expanded_source_families[0])
    expanded_family_sources = agent.s.neighbours(
        expanded_source_families[0], "has_source_procedure")
    expanded_family_source_ids = {
        agent.attrs(source).get("procedure_id") for source in expanded_family_sources}
    assert expanded_attrs["procedure_id"] not in expanded_family_source_ids
    assert "expansion-target-independent-history" in expanded_family_source_ids
    assert all(expanded_attrs["procedure_id"] not in {
        agent.attrs(source).get("procedure_id") for source in
        agent.s.neighbours(family, "has_source_procedure")}
        for family in agent.nodes("ProcedureProgramFamily"))
    assert expanded_source_family_attrs["executable"] is False
    assert expanded_source_family_attrs["shared_component"] == "main_path_role_program_only"
    assert expanded_source_family_attrs["revision_extensions_transferred"] is False
    assert expanded_attrs["version_id"] not in expanded_source_family_attrs["source_version_ids"]

    _procedure_definition(agent, "revision-hop-target-a", "fourth-model", "fourth-task-a",
                         [("scan_object", "object-start-a", "object-mid-a", "joule"),
                          ("confirm_object", "object-mid-a", "object-goal-a", "joule")])
    _procedure_definition(agent, "revision-hop-target-b", "fourth-model", "fourth-task-b",
                         [("scan_object", "object-start-b", "object-mid-b", "joule"),
                          ("confirm_object", "object-mid-b", "object-goal-b", "joule")])
    for _ in range(6):
        agent.s.tick(1000)
    revision_hop_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                             if agent.attrs(binding).get("family_id") ==
                             expanded_source_family_attrs["family_id"] and
                             agent.attrs(binding).get("target_model_id") == "fourth-model"]
    assert len(revision_hop_bindings) == 2
    assert all(agent.attrs(binding)["status"] == "target_qualified"
               for binding in revision_hop_bindings)
    revision_hop_binding = next(binding for binding in revision_hop_bindings
                                if agent.attrs(binding).get("target_procedure_id") ==
                                "revision-hop-target-a")

    # Exercise a wider target-local branch on the acquired third-domain
    # binding. The branch stays under the same qualified parent procedure;
    # every intermediate effect must be receipt-verified before dispatch.
    expanded_target = next(node for node in agent.nodes("ProcedureDefinition")
                           if agent.attrs(node).get("procedure_id") ==
                           expanded_attrs["procedure_id"])
    two_step_recovery = [
        ("step", 0, "recover_cell", "unexpected-state", "recovery-mid",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
        ("step", 1, "confirm_cell", "recovery-mid", "cells-lower",
         1.0, [[0.0]], [1.0], [[0.0]], [1.0], "cell"),
    ]
    agent.s.set_attr(expanded_target, "recovery_branch_program_term", two_step_recovery)
    agent.s.set_attr(expanded_target, "recovery_branch_resume_state", "cells-lower")

    recovery_reflex = agent.s.add_node("Reflex", {
        "name": "recover_cell", "response": "procedure_sink:recover_cell",
    })
    confirm_recovery_reflex = agent.s.add_node("Reflex", {
        "name": "confirm_cell", "response": "procedure_sink:confirm_cell",
    })
    agent.s.add_edge(agent.ag, "has_reflex", recovery_reflex, {})
    agent.s.add_edge(agent.ag, "has_reflex", confirm_recovery_reflex, {})
    recovery_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "expanded-recovery-call", "status": "pending",
        "source_epoch": 30.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", recovery_call, {})
    agent.s.add_edge(recovery_call, "calls_through_binding", expansion_family_binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    invocation = agent.s.neighbours(recovery_call, "has_procedure_execution")[0]
    first_recovery_action = agent.s.neighbours(recovery_call, "has_action_request")[0]
    assert agent.attrs(first_recovery_action)["action_key"] == "inspect_cell"

    def attach_verified_effect(action, receipt_id, observed_state, epoch=30.0):
        action_attrs = agent.attrs(action)
        agent.s.set_attr(action, "status", "emitted")
        agent.s.set_attr(action, "sink_receipt_id", receipt_id)
        auth = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": action_attrs["request_id"],
            "action_key": action_attrs["action_key"],
            "sink_route": action_attrs["sink_route"], "source_epoch": epoch,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": action_attrs["request_id"],
            "sink_receipt_id": receipt_id, "source_epoch": epoch,
            "observed_state_key": observed_state,
        })
        agent.s.add_edge(action, "has_action_authorization", auth, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})

    scan_reflex = agent.s.add_node("Reflex", {
        "name": "scan_object", "response": "procedure_sink:scan_object",
    })
    confirm_reflex = agent.s.add_node("Reflex", {
        "name": "confirm_object", "response": "procedure_sink:confirm_object",
    })
    agent.s.add_edge(agent.ag, "has_reflex", scan_reflex, {})
    agent.s.add_edge(agent.ag, "has_reflex", confirm_reflex, {})
    revision_hop_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "revised-source-fourth-domain-call", "status": "pending",
        "source_epoch": 32.0, "entry_state_key": "object-start-a",
        "goal_state_key": "object-goal-a",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", revision_hop_call, {})
    agent.s.add_edge(revision_hop_call, "calls_through_binding", revision_hop_binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    revision_hop_actions = agent.s.neighbours(revision_hop_call, "has_action_request")
    assert agent.attrs(revision_hop_actions[0])["action_key"] == "scan_object"
    attach_verified_effect(revision_hop_actions[0], "revision-hop-scan", "object-mid-a", 32.0)
    for _ in range(3):
        agent.s.tick(1000)
    revision_hop_actions = agent.s.neighbours(revision_hop_call, "has_action_request")
    assert agent.attrs(revision_hop_actions[1])["action_key"] == "confirm_object"
    attach_verified_effect(revision_hop_actions[1], "revision-hop-confirm", "object-goal-a", 32.0)
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.attrs(revision_hop_call)["status"] == "completed"

    attach_verified_effect(first_recovery_action, "expanded-unexpected-receipt",
                           "unexpected-state")
    for _ in range(4):
        agent.s.tick(1000)
    branch_actions = agent.s.neighbours(recovery_call, "has_action_request")
    assert len(branch_actions) == 2
    branch_action = branch_actions[1]
    assert agent.attrs(branch_action)["action_key"] == "recover_cell"
    assert agent.attrs(branch_action)["procedure_branch"] is True
    assert agent.attrs(branch_action)["expected_state_key"] == "recovery-mid"
    assert agent.attrs(branch_action)["recovery_branch_cursor"] == 0
    assert agent.attrs(invocation)["branch_status"] == "recovery_pending"

    attach_verified_effect(branch_action, "expanded-recovery-receipt-0", "recovery-mid")
    for _ in range(4):
        agent.s.tick(1000)
    resumed_actions = agent.s.neighbours(recovery_call, "has_action_request")
    assert len(resumed_actions) == 3
    second_branch_action = resumed_actions[2]
    assert agent.attrs(second_branch_action)["action_key"] == "confirm_cell"
    assert agent.attrs(second_branch_action)["procedure_branch"] is True
    assert agent.attrs(second_branch_action)["recovery_branch_cursor"] == 1
    assert agent.attrs(second_branch_action)["procedure_step_index"] == 0
    assert agent.attrs(second_branch_action)["expected_state_key"] == "cells-lower"
    assert agent.attrs(invocation)["current_step_index"] == 0

    attach_verified_effect(second_branch_action, "expanded-recovery-receipt-1",
                           "cells-lower")
    for _ in range(4):
        agent.s.tick(1000)
    resumed_actions = agent.s.neighbours(recovery_call, "has_action_request")
    assert len(resumed_actions) == 4
    resumed_request_ids = [agent.attrs(action)["request_id"] for action in resumed_actions]
    assert len(set(resumed_request_ids)) == len(resumed_request_ids)
    terminal_action = resumed_actions[3]
    assert agent.attrs(terminal_action)["action_key"] == "locate_cell"
    assert agent.attrs(terminal_action)["procedure_step_index"] == 1
    assert agent.attrs(terminal_action)["procedure_branch"] is False
    assert agent.attrs(invocation)["current_step_index"] == 1
    attach_verified_effect(terminal_action, "expanded-terminal-receipt", "locate_item")
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.attrs(recovery_call)["status"] == "completed"
    assert agent.attrs(recovery_call)["completion_receipt_id"] == "expanded-terminal-receipt"
    assert agent.attrs(invocation)["status"] == "completed"

    unmatched_guard_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "expanded-recovery-unmatched-guard", "status": "pending",
        "source_epoch": 31.0, "entry_state_key": "cells-start",
        "goal_state_key": "locate_item",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", unmatched_guard_call, {})
    agent.s.add_edge(unmatched_guard_call, "calls_through_binding",
                     expansion_family_binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    unmatched_action = agent.s.neighbours(unmatched_guard_call, "has_action_request")[0]
    attach_verified_effect(unmatched_action, "unmatched-guard-receipt", "different-state",
                           epoch=31.0)
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.attrs(unmatched_guard_call)["status"] == "failed_verified_effect_mismatch"
    assert len(agent.s.neighbours(unmatched_guard_call, "has_action_request")) == 1

    mismatched_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call-wrong-entry", "status": "pending",
        "source_epoch": 11.0, "entry_state_key": "unbound-entry",
        "goal_state_key": "locate_item",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", mismatched_call, {})
    agent.s.add_edge(mismatched_call, "calls_through_binding", binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.attrs(mismatched_call)["status"] == "rejected_revoked_binding"
    assert agent.s.neighbours(mismatched_call, "has_action_request") == []

    duplicate_call = agent.s.add_node("ProcedureCallRequest", {
        "call_id": "third-domain-parent-call-duplicate-evidence", "status": "pending",
        "source_epoch": 12.0, "entry_state_key": "object-start-a",
        "goal_state_key": "object-goal-a",
    })
    agent.s.add_edge(agent.ag, "has_procedure_call_request", duplicate_call, {})
    agent.s.add_edge(duplicate_call, "calls_through_binding", revision_hop_binding, {})
    for _ in range(3):
        agent.s.tick(1000)
    duplicate_invocation = agent.s.neighbours(duplicate_call, "has_procedure_execution")[0]
    duplicate_action = agent.s.neighbours(duplicate_call, "has_action_request")[0]
    duplicate_attrs = agent.attrs(duplicate_action)
    agent.s.set_attr(duplicate_action, "status", "emitted")
    agent.s.set_attr(duplicate_action, "sink_receipt_id", "duplicate-evidence-receipt")
    duplicate_authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": duplicate_attrs["request_id"],
        "action_key": "scan_object", "sink_route": "procedure_sink:scan_object",
        "source_epoch": 12.0,
    })
    duplicate_observation_a = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": duplicate_attrs["request_id"],
        "sink_receipt_id": "duplicate-evidence-receipt", "source_epoch": 12.0,
        "observed_state_key": "object-mid-a",
    })
    duplicate_observation_b = agent.s.add_node("ProcedureActionObservation", {
        "status": "verified", "action_request_id": duplicate_attrs["request_id"],
        "sink_receipt_id": "duplicate-evidence-receipt", "source_epoch": 12.0,
        "observed_state_key": "object-mid-a",
    })
    agent.s.add_edge(duplicate_action, "has_action_authorization", duplicate_authorization, {})
    agent.s.add_edge(duplicate_action, "has_procedure_action_observation", duplicate_observation_a, {})
    agent.s.add_edge(duplicate_action, "has_procedure_action_observation", duplicate_observation_b, {})
    for _ in range(3):
        agent.s.tick(1000)
    assert agent.attrs(duplicate_call)["status"] == "halted_ambiguous_receipt"
    assert agent.attrs(duplicate_invocation)["status"] == "halted_ambiguous_receipt"
    assert agent.attrs(duplicate_invocation)["current_step_index"] == 0


def test_expanded_revision_retains_receipts_only_for_unchanged_main_path():
    agent = _procedure_family_agent()
    parent_program = [
        ("step", 0, "inspect", "start", "middle", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
        ("step", 1, "finish", "middle", "goal", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "unit"),
    ]
    parent = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "revision-lineage-parent", "version_id": "revision-lineage-parent:v1",
        "status": "candidate", "source_model_id": "model-a", "source_task_id": "task-a",
        "step_count": 2, "program_term": parent_program,
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", parent, {})
    parent_steps = []
    for index in (1, 2):
        program_step = parent_program[index - 1]
        action = agent.s.add_node("ActionRequest", {
            "status": "emitted", "request_id": f"revision-lineage-parent:request:{index}",
            "action_key": program_step[2], "sink_route": f"sink:{program_step[2]}",
            "source_epoch": 7.0, "sink_receipt_id": f"revision-lineage-parent:receipt:{index}",
        })
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": f"revision-lineage-parent:request:{index}",
            "action_key": program_step[2], "sink_route": f"sink:{program_step[2]}",
            "source_epoch": 7.0,
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": f"revision-lineage-parent:request:{index}",
            "sink_receipt_id": f"revision-lineage-parent:receipt:{index}",
            "source_epoch": 7.0, "observed_state_key": program_step[4],
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        step = agent.s.add_node("ProcedureStep", {
            "step_id": f"revision-lineage-parent:step:{index}", "step_index": index,
            "source_request_id": f"revision-lineage-parent:request:{index}",
            "source_receipt_id": f"revision-lineage-parent:receipt:{index}",
            "source_epoch": 7.0, "binding_status": "source_local_verified",
            "operation_key": program_step[2], "precondition_state_key": program_step[3],
            "expected_state_key": program_step[4], "effect_duration": program_step[5],
            "effect_values": program_step[6], "required_effort": program_step[7],
            "effect_times": program_step[8], "effect_widths": program_step[9],
            "intervention_unit": program_step[10],
        })
        agent.s.add_edge(parent, "has_procedure_step", step, {})
        agent.s.add_edge(step, "derived_from_action_request", action, {})
        parent_steps.append(step)

    expanded = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "revision-lineage-expanded", "version_id": "revision-lineage-expanded:v2",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_model_id": "model-a", "source_task_id": "task-a",
        "step_count": 2, "program_term": parent_program,
        "evidence_status": "revision_held_out_receipts_verified",
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", expanded, {})
    agent.s.add_edge(expanded, "revises_procedure", parent, {})

    changed_main_path = [*parent_program]
    changed_main_path[0] = ("step", 0, "different_inspect", "start", "middle",
                            1.0, [[0.0]], [1.0], [[0.0]], [1.0], "unit")
    unsafe_revision = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "revision-lineage-changed", "version_id": "revision-lineage-changed:v2",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_model_id": "model-a", "source_task_id": "task-a",
        "step_count": 2, "program_term": changed_main_path,
        "evidence_status": "revision_held_out_receipts_verified",
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", unsafe_revision, {})
    agent.s.add_edge(unsafe_revision, "revises_procedure", parent, {})

    for _ in range(4):
        agent.s.tick(1000)
    assert set(agent.s.neighbours(expanded, "has_procedure_step")) == set(parent_steps)
    assert agent.s.neighbours(unsafe_revision, "has_procedure_step") == []

    mismatched_evidence = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "revision-lineage-mismatched-evidence",
        "version_id": "revision-lineage-mismatched-evidence:v2",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_model_id": "model-a", "source_task_id": "task-a", "step_count": 2,
        "program_term": parent_program,
        "evidence_status": "revision_held_out_receipts_verified",
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", mismatched_evidence, {})
    agent.s.add_edge(mismatched_evidence, "revises_procedure", parent, {})
    agent.s.set_attr(parent_steps[0], "required_effort", [999.0])
    for _ in range(3):
        agent.s.tick(1000)
    assert parent_steps[0] not in agent.s.neighbours(mismatched_evidence, "has_procedure_step")
    assert parent_steps[1] in agent.s.neighbours(mismatched_evidence, "has_procedure_step")


def test_expanded_revision_retains_scoped_planner_steps_with_imagined_receipts():
    agent = _procedure_family_agent()
    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "require_authority_scope_for_transfer", 1.0)
    # The planner program may encode effort across time while the measured
    # ProcedureStep stores a normalized action-level effort. The receipt-linked
    # native profile is the authority for the retained step's measured profile.
    program = [("step", 0, "inspect", "start", "goal", 1.0,
                [[0.0]], [1, 2, 3], [[0.0]], [1.0], "unit")]
    scope = agent.s.add_node("ControlAuthorityScope", {
        "scope_id": "parent-step-scope", "scope_token": "scope:parent-step",
    })
    action = agent.s.add_node("ActionRequest", {
        "status": "emitted", "request_id": "parent-request",
        "action_key": "inspect", "sink_route": "native:inspect",
        "source_epoch": 3.0, "sink_receipt_id": "parent-receipt",
        "authority_scope_required": True, "authority_scope_token": "scope:parent-step",
    })
    authorization = agent.s.add_node("ActionAuthorization", {
        "status": "consumed", "request_id": "parent-request", "action_key": "inspect",
        "sink_route": "native:inspect", "source_epoch": 3.0,
        "authority_scope_token": "scope:parent-step",
    })
    observation = agent.s.add_node("ImaginedActionObservation", {
        "status": "verified", "action_request_id": "parent-request",
        "sink_receipt_id": "parent-receipt", "source_epoch": 3.0,
        "observed_state_key": "goal",
    })
    profile = agent.s.add_node("ProcedureActionProfileObservation", {
        "status": "verified", "evidence_origin": "native_sink_measurement",
        "action_request_id": "parent-request", "sink_receipt_id": "parent-receipt",
        "source_epoch": 3.0, "observed_state_key": "goal",
        "observed_duration": 1.0, "observed_effort": [1.0],
        "observed_intervention_unit": "unit",
    })
    parent = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "scoped-planner-parent", "version_id": "scoped-planner-parent:v1",
        "status": "candidate", "evidence_status": "whole_path_receipt_verified",
        "feedback_chain_status": "verified", "source_model_id": "model-a",
        "source_task_id": "task-a", "step_count": 1, "program_term": program,
    })
    step = agent.s.add_node("ProcedureStep", {
        "step_id": "scoped-planner-parent:step:1", "step_index": 1.0,
        "binding_status": "source_local_verified", "operation_key": "inspect",
        "precondition_state_key": "start", "expected_state_key": "goal",
        "effect_duration": 1.0, "effect_values": [[0.0]],
        "required_effort": [1.0], "intervention_unit": "unit",
        "source_request_id": "parent-request", "source_receipt_id": "parent-receipt",
        "source_epoch": 3.0, "authority_scope_token": "scope:parent-step",
    })
    revision = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "scoped-planner-expansion", "version_id": "scoped-planner-expansion:v1",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified", "source_model_id": "model-a",
        "source_task_id": "task-a", "step_count": 1, "program_term": program,
    })
    for source, edge, target in (
        (agent.ag, "has_procedure_definition", parent),
        (agent.ag, "has_procedure_definition", revision),
        (revision, "revises_procedure", parent),
        (parent, "has_procedure_step", step),
        (step, "derived_from_action_request", action),
        (step, "has_authority_scope", scope),
        (action, "has_authority_scope", scope),
        (action, "has_action_authorization", authorization),
        (action, "has_action_observation", observation),
        (action, "has_action_profile_observation", profile),
    ):
        agent.s.add_edge(source, edge, target, {})

    for _ in range(4):
        agent.s.tick(1000)

    assert agent.s.neighbours(revision, "has_procedure_step") == [step]
    assert agent.s.neighbours(step, "has_authority_scope") == [scope]
    assert agent.attrs(step)["authority_scope_token"] == "scope:parent-step"


def test_target_alignment_rejects_same_source_and_incompatible_structure():
    same_source = _procedure_family_agent()
    _procedure_definition(same_source, "spatial-a", "spatial-model", "spatial-task-a",
                         [("probe", "a", "b", "joule"),
                          ("probe", "b", "c", "joule")])
    _procedure_definition(same_source, "records-b", "records-model", "records-task",
                         [("read", "x", "y", "joule"),
                          ("read", "y", "z", "joule")])
    for _ in range(3):
        same_source.s.tick(1000)
    _procedure_definition(same_source, "same-source-target", "spatial-model", "target-task",
                         [("inspect", "p", "q", "joule"),
                          ("inspect", "q", "r", "joule")])
    for _ in range(3):
        same_source.s.tick(1000)
    assert not same_source.nodes("ProcedureProgramBinding")

    incompatible = _procedure_family_agent()
    _procedure_definition(incompatible, "spatial-a", "spatial-model", "spatial-task",
                         [("probe", "a", "b", "joule"),
                          ("probe", "b", "c", "joule")])
    _procedure_definition(incompatible, "records-b", "records-model", "records-task",
                         [("read", "x", "y", "joule"),
                          ("read", "y", "z", "joule")])
    for _ in range(3):
        incompatible.s.tick(1000)
    _procedure_definition(incompatible, "wrong-arity", "third-model", "third-task",
                         [("inspect", "p", "q", "joule")])
    for _ in range(3):
        incompatible.s.tick(1000)
    assert not incompatible.nodes("ProcedureProgramBinding")

    unrelated = _procedure_family_agent()
    _procedure_definition(unrelated, "audio-sequence", "audio-model", "audio-task",
                         [("oscillate", "a0", "a1", "hertz"),
                          ("modulate", "a1", "a2", "hertz")])
    _procedure_definition(unrelated, "chemistry-sequence", "chemistry-model",
                         "chemistry-task",
                         [("combine", "b0", "b1", "hertz"),
                          ("separate", "b1", "b2", "hertz")])
    for _ in range(4):
        unrelated.s.tick(1000)
    families = [family for family in unrelated.nodes("ProcedureProgramFamily")
                if unrelated.attrs(family).get("source_pair") ==
                ("audio-sequence", "chemistry-sequence")]
    assert len(families) == 1
    _procedure_definition(unrelated, "cell-target", "cell-model", "cell-task",
                         [("inspect_cell", "c0", "c1", "joule"),
                          ("locate_cell", "c1", "c2", "joule")])
    for _ in range(4):
        unrelated.s.tick(1000)
    assert not [binding for binding in unrelated.nodes("ProcedureProgramBinding")
                if unrelated.attrs(binding).get("target_procedure_id") == "cell-target"], (
        "a structurally plausible source family with an incompatible intervention unit "
        "must not qualify the target")

    unordered = _procedure_family_agent()
    _procedure_definition(unordered, "ordered-source-a", "ordered-model-a", "ordered-task-a",
                         [("compare", "bounds-a", "lower-half-a", "unit"),
                          ("probe", "lower-half-a", "target-a", "unit")])
    _procedure_definition(unordered, "ordered-source-b", "ordered-model-b", "ordered-task-b",
                         [("read", "indices-b", "lower-range-b", "unit"),
                          ("inspect", "lower-range-b", "item-b", "unit")])
    for _ in range(4):
        unordered.s.tick(1000)
    _procedure_definition(
        unordered, "unordered-candidate-target", "unordered-model", "unordered-task",
        [("compare_candidate_a", "collection", "candidate_a_tested", "unit"),
         ("compare_candidate_b", "collection", "candidate_b_tested", "unit")])
    for _ in range(4):
        unordered.s.tick(1000)
    assert not [binding for binding in unordered.nodes("ProcedureProgramBinding")
                if unordered.attrs(binding).get("target_procedure_id") ==
                "unordered-candidate-target"], (
        "a linear comparison procedure must abstain when the first observation "
        "does not causally establish the next step's precondition")


def test_surface_unrelated_domains_transfer_only_after_two_target_histories():
    agent = _procedure_family_agent()
    audio = _procedure_definition(
        agent, "audio-sequence", "audio-model", "audio-task",
        [("oscillate", "a0", "a1", "hertz"),
         ("modulate", "a1", "a2", "hertz")])
    chemistry = _procedure_definition(
        agent, "chemistry-sequence", "chemistry-model", "chemistry-task",
        [("combine", "b0", "b1", "hertz"),
         ("separate", "b1", "b2", "hertz")])
    for _ in range(4):
        agent.s.tick(1000)
    families = [family for family in agent.nodes("ProcedureProgramFamily")
                if agent.attrs(family).get("source_pair") ==
                ("audio-sequence", "chemistry-sequence")]
    assert len(families) == 1

    first_target = _procedure_definition(
        agent, "cell-sequence-a", "cell-model", "cell-task-a",
        [("inspect_cell", "c0", "c1", "hertz"),
         ("locate_cell", "c1", "c2", "hertz")])
    for _ in range(4):
        agent.s.tick(1000)
    first_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                      if agent.attrs(binding).get("target_procedure_id") ==
                      "cell-sequence-a"]
    assert len(first_bindings) == 1
    assert agent.attrs(first_bindings[0])["status"] == "target_alignment_candidate"
    assert agent.attrs(first_bindings[0]).get("execution_eligible") is not True

    second_target = _procedure_definition(
        agent, "cell-sequence-b", "cell-model", "cell-task-b",
        [("inspect_cell", "c0", "c1", "hertz"),
         ("locate_cell", "c1", "c2", "hertz")])
    for _ in range(5):
        agent.s.tick(1000)
    assert agent.attrs(first_target)["source_model_id"] == \
        agent.attrs(second_target)["source_model_id"] == "cell-model"
    assert agent.attrs(first_bindings[0])["status"] == "target_qualified"
    qualification = agent.s.neighbours(first_bindings[0], "has_binding_qualification")
    assert len(qualification) == 1
    qualification_attrs = agent.attrs(qualification[0])
    assert qualification_attrs["target_task_pair"] == ("cell-task-a", "cell-task-b")
    assert qualification_attrs["receipt_verified_history_count"] == 2


def test_hidden_unrelated_source_family_does_not_predict_heldout_target_success():
    agent = _procedure_family_agent()
    audio = _procedure_definition(
        agent, "audio-sequence", "audio-model", "audio-task",
        [("oscillate", "a0", "a1", "opaque-unit"),
         ("modulate", "a1", "a2", "opaque-unit")])
    chemistry = _procedure_definition(
        agent, "chemistry-sequence", "chemistry-model", "chemistry-task",
         [("combine", "b0", "b1", "opaque-unit"),
         ("separate", "b1", "b2", "opaque-unit")])
    agent.s.set_attr(audio, "source_goal_outcome_invariant_id", "rhythm-outcome")
    agent.s.set_attr(chemistry, "source_goal_outcome_invariant_id", "chemistry-outcome")
    for _ in range(4):
        agent.s.tick(1000)

    target = _procedure_definition(
        agent, "cell-sequence", "cell-model", "cell-task-a",
        [("inspect_cell", "c0", "c1", "opaque-unit"),
         ("locate_cell", "c1", "goal", "opaque-unit")])
    agent.s.set_attr(target, "source_goal_outcome_invariant_id", "cell-location-outcome")
    for _ in range(4):
        agent.s.tick(1000)
    binding = next(binding for binding in agent.nodes("ProcedureProgramBinding")
                   if agent.attrs(binding).get("target_procedure_id") == "cell-sequence")
    assert agent.attrs(binding)["status"] == "target_alignment_candidate"
    assert agent.attrs(binding).get("execution_eligible") is not True

    # These evaluator-only labels are intentionally never added to the graph.
    hidden_task_families = {
        "audio-sequence": "rhythm-production",
        "chemistry-sequence": "chemical-synthesis",
        "cell-sequence": "cell-localization",
    }
    assert len({hidden_task_families[source] for source in
                ("audio-sequence", "chemistry-sequence")}) == 2
    assert hidden_task_families["cell-sequence"] not in {
        hidden_task_families["audio-sequence"],
        hidden_task_families["chemistry-sequence"],
    }
    assert all("hidden_task_family" not in agent.attrs(node)
               for node in agent.nodes("ProcedureDefinition"))

    agent.s.set_attr(agent.nodes("ProcessLiftingPolicy")[0],
                     "source_assisted_target_qualification_enabled", 1.0)
    for _ in range(4):
        agent.s.tick(1000)
    binding_attrs = agent.attrs(binding)
    assert binding_attrs["status"] == "target_alignment_candidate"
    assert binding_attrs.get("execution_eligible") is not True
    assert agent.s.neighbours(binding, "has_binding_qualification") == []


    def evaluate(actions, transitions):
        state = "c0"
        for action in actions:
            state = transitions.get((state, action), state)
        return state == "goal"

    target_actions = [instruction[2] for instruction in agent.attrs(target)["program_term"]]
    training_transitions = {
        ("c0", "inspect_cell"): "c1",
        ("c1", "locate_cell"): "goal",
    }
    heldout_cases = {
        "warmup-required": {
            "transitions": {
                ("c0", "inspect_cell"): "uncalibrated-cell-state",
                ("calibrated-cell-state", "inspect_cell"): "c1",
                ("c1", "locate_cell"): "goal",
                ("c0", "calibrate_cell"): "calibrated-cell-state",
            },
            "repaired_plan": ["calibrate_cell", "inspect_cell", "locate_cell"],
        },
        "stale-reading": {
            "transitions": {
                ("c0", "inspect_cell"): "stale-cell-state",
                ("stale-cell-state", "repair_cell"): "c0-repaired",
                ("c0-repaired", "inspect_cell"): "c1",
                ("c1", "locate_cell"): "goal",
            },
            "repaired_plan": ["inspect_cell", "repair_cell", "inspect_cell",
                              "locate_cell"],
        },
    }
    assert evaluate(target_actions, training_transitions)
    heldout_results = {}
    for context_id, case in heldout_cases.items():
        heldout_results[context_id] = {
            "transferred_program_succeeded": evaluate(target_actions, case["transitions"]),
            "target_repaired_plan_succeeded": evaluate(case["repaired_plan"],
                                                        case["transitions"]),
            "repaired_plan_actions": len(case["repaired_plan"]),
        }
    assert heldout_results == {
        "warmup-required": {"transferred_program_succeeded": False,
                            "target_repaired_plan_succeeded": True,
                            "repaired_plan_actions": 3},
        "stale-reading": {"transferred_program_succeeded": False,
                          "target_repaired_plan_succeeded": True,
                          "repaired_plan_actions": 4},
    }
    assert sum(result["transferred_program_succeeded"]
               for result in heldout_results.values()) == 0
    assert all(result["target_repaired_plan_succeeded"]
               for result in heldout_results.values())


def test_source_assisted_transfer_abstains_without_grounded_outcome_invariant():
    agent = _procedure_family_agent()
    _procedure_definition(
        agent, "source-a", "audio-model", "audio-task",
        [("oscillate", "a0", "a1", "opaque-unit"),
         ("modulate", "a1", "a2", "opaque-unit")])
    _procedure_definition(
        agent, "source-b", "chemistry-model", "chemistry-task",
        [("combine", "b0", "b1", "opaque-unit"),
         ("separate", "b1", "b2", "opaque-unit")])
    for _ in range(4):
        agent.s.tick(1000)

    target = _procedure_definition(
        agent, "target-without-outcome", "cell-model", "cell-task",
        [("inspect_cell", "c0", "c1", "opaque-unit"),
         ("locate_cell", "c1", "goal", "opaque-unit")])
    assert "source_goal_outcome_invariant_id" not in agent.attrs(target)
    for _ in range(4):
        agent.s.tick(1000)
    binding = next(
        candidate for candidate in agent.nodes("ProcedureProgramBinding")
        if agent.attrs(candidate).get("target_procedure_id") ==
        "target-without-outcome")
    assert agent.attrs(binding)["status"] == "target_alignment_candidate"

    policy = agent.nodes("ProcessLiftingPolicy")[0]
    agent.s.set_attr(policy, "source_assisted_target_qualification_enabled", 1.0)
    for _ in range(4):
        agent.s.tick(1000)
    assert agent.attrs(binding)["status"] == "target_alignment_candidate"
    assert agent.attrs(binding).get("execution_eligible") is not True
    assert agent.s.neighbours(binding, "has_binding_qualification") == []


def test_simplifying_expanded_procedure_rebases_and_reverifies_recovery_branch():
    agent = _family_agent()
    main_program = [
        ("step", 0, "warm_index", "s0", "prepared", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "inspect_item", "prepared", "inspected", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 2, "locate_item", "inspected", "goal", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    branch_program = [
        ("step", 0, "recover_item", "blocked", "recovered", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "verify_recovery", "recovered", "inspected", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    parent = agent.s.add_node("ProcedureDefinition", {
        "procedure_id": "expanded-parent", "version_id": "expanded-parent:v1",
        "status": "candidate", "revision_kind": "expand_guarded_recovery_branch",
        "source_model_id": "item-model", "source_task_id": "item-task",
        "source_epoch": 1.0, "entry_state_key": "s0", "goal_state_key": "goal",
        "step_count": 3, "program_term": main_program,
        "recovery_branch_step_index": 1, "recovery_branch_guard_state": "blocked",
        "recovery_branch_resume_state": "inspected",
        "recovery_branch_program_term": branch_program,
        "evidence_status": "revision_held_out_receipts_verified",
        "feedback_chain_status": "verified",
    })
    agent.s.add_edge(agent.ag, "has_procedure_definition", parent, {})
    parent_branch = agent.s.add_node("ProcedureStep", {
        "step_id": "expanded-parent:v1:branch:0", "step_index": 1,
        "branch_step_index": 0, "binding_status": "source_local_verified",
        "operation_key": "recover_item", "precondition_state_key": "blocked",
        "expected_state_key": "recovered", "effect_duration": 1.0,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "joule", "source_request_id": "parent-branch-request",
        "source_receipt_id": "parent-branch-receipt", "source_epoch": 1.0,
    })
    agent.s.add_edge(parent, "has_recovery_branch_step", parent_branch, {})
    parent_branch_second = agent.s.add_node("ProcedureStep", {
        "step_id": "expanded-parent:v1:branch:1", "step_index": 1,
        "branch_step_index": 1, "binding_status": "source_local_verified",
        "operation_key": "verify_recovery", "precondition_state_key": "recovered",
        "expected_state_key": "inspected", "effect_duration": 1.0,
        "effect_values": [[0.0]], "required_effort": [1.0],
        "effect_times": [[0.0]], "effect_widths": [1.0],
        "intervention_unit": "joule", "source_request_id": "parent-verify-request",
        "source_receipt_id": "parent-verify-receipt", "source_epoch": 1.0,
    })
    agent.s.add_edge(parent, "has_recovery_branch_step", parent_branch_second, {})

    revised_program = [
        ("step", 0, "inspect_item", "s0", "inspected", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
        ("step", 1, "locate_item", "inspected", "goal", 1.0,
         [[0.0]], [1.0], [[0.0]], [1.0], "joule"),
    ]
    revised_roles = [
        ("step", 0, ("action", "inspect_item"), ("input_state", "s0"),
         ("effect_state", "inspected"), ("operation_profile", ("duration", 1.0),
          ("effort", [1.0]), ("unit", "joule")),
         ("input_from_previous_receipt", False),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
        ("step", 1, ("action", "locate_item"), ("input_state", "inspected"),
         ("effect_state", "goal"), ("operation_profile", ("duration", 1.0),
          ("effort", [1.0]), ("unit", "joule")),
         ("input_from_previous_receipt", True),
         ("previous_effect_matches_input", True),
         ("effect_signature", ("value_channels", 1), ("width_channels", 1))),
    ]
    proposal_id = "expanded-parent:simplify-remove-warmup"
    proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": proposal_id, "status": "unassessed_ablation_candidate",
        "revision_kind": "simplify_remove_step", "parent_procedure_id": "expanded-parent",
        "omitted_step_index": 0, "proposed_program_term": revised_program,
        "proposed_role_program_term": revised_roles, "step_count": 2,
        "executable": False,
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", proposal, {})
    agent.s.add_edge(proposal, "revises_target_procedure", parent, {})
    version_id = f"{proposal_id}:held-out:v1"
    evaluation = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "simplified-expanded-parent-heldout",
        "status": "held_out_evaluation_passed", "held_out_case_count": 3,
        "receipt_verified_history_count": 3, "target_context_pair": (
            "normal", "blocked-a", "blocked-b"),
        "transfer_partition_role": "target_held_out", "all_receipts_verified": True,
        "coverage_preserved": True, "constraints_preserved": True,
        "regression_count": 0, "false_activation_count": 0,
        "recovery_branch_dispatch_count": 2,
        "recovery_branch_step_index": 0,
        "recovery_branch_guard_state": "blocked",
        "recovery_branch_resume_state": "inspected",
        "recovery_branch_program_term": branch_program,
        "evidence_origin": "native_g3_held_out_execution",
    })
    agent.s.add_edge(proposal, "has_revision_evaluation", evaluation, {})
    for suffix, context_id, epoch in (("a", "blocked-a", 21.0),
                                     ("b", "blocked-b", 22.0)):
        for branch_index, branch_step in enumerate(branch_program):
            operation = branch_step[2]
            request_id = f"simplified-branch-request-{branch_index}-{suffix}"
            receipt_id = f"simplified-branch-receipt-{branch_index}-{suffix}"
            route = f"native:simplified:{operation}"
            action = agent.s.add_node("ActionRequest", {
                "status": "emitted", "request_id": request_id,
                "task_context_id": context_id,
                "action_key": operation, "sink_route": route,
                "source_epoch": epoch, "sink_receipt_id": receipt_id,
                "precondition_state_key": branch_step[3],
                "expected_state_key": branch_step[4],
            })
            authorization = agent.s.add_node("ActionAuthorization", {
                "status": "consumed", "request_id": request_id,
                "action_key": operation, "sink_route": route, "source_epoch": epoch,
            })
            observation = agent.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": receipt_id, "source_epoch": epoch,
                "observed_state_key": branch_step[4],
            })
            evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
                "evidence_id": f"simplified-branch-evidence-{branch_index}-{suffix}",
                "procedure_version_id": version_id, "revision_step_index": 0,
                "branch_program_index": branch_index,
                "evidence_role": "recovery_branch", "task_context_id": context_id,
                "status": "receipt_verified_step_success",
            })
            for node, edge, target in (
                    (action, "has_action_authorization", authorization),
                    (action, "has_procedure_action_observation", observation),
                    (evaluation, "has_revision_step_evidence", evidence),
                    (evidence, "has_step_action_request", action)):
                agent.s.add_edge(node, edge, target, {})

    # Branch receipts alone cannot promote the simplified main path. Record
    # each retained main-path step in all three held-out contexts as well.
    for step_index, step in enumerate(revised_program):
        for suffix, context_id, epoch in (("normal", "normal", 23.0),
                                         ("a", "blocked-a", 24.0),
                                         ("b", "blocked-b", 25.0)):
            request_id = f"simplified-main-request-{step_index}-{suffix}"
            receipt_id = f"simplified-main-receipt-{step_index}-{suffix}"
            route = f"native:simplified-main:{step[2]}"
            action = agent.s.add_node("ActionRequest", {
                "status": "emitted", "request_id": request_id,
                "task_context_id": context_id,
                "action_key": step[2], "sink_route": route,
                "source_epoch": epoch, "sink_receipt_id": receipt_id,
                "precondition_state_key": step[3], "expected_state_key": step[4],
            })
            authorization = agent.s.add_node("ActionAuthorization", {
                "status": "consumed", "request_id": request_id,
                "action_key": step[2], "sink_route": route, "source_epoch": epoch,
            })
            observation = agent.s.add_node("ProcedureActionObservation", {
                "status": "verified", "action_request_id": request_id,
                "sink_receipt_id": receipt_id, "source_epoch": epoch,
                "observed_state_key": step[4],
            })
            evidence = agent.s.add_node("ProcedureRevisionStepEvidence", {
                "evidence_id": f"simplified-main-evidence-{step_index}-{suffix}",
                "procedure_version_id": version_id,
                "revision_step_index": step_index,
                "evidence_role": "simplified_program_step",
                "task_context_id": context_id,
                "status": "receipt_verified_step_success",
            })
            for node, edge, target in (
                    (action, "has_action_authorization", authorization),
                    (action, "has_procedure_action_observation", observation),
                    (evaluation, "has_revision_step_evidence", evidence),
                    (evidence, "has_step_action_request", action)):
                agent.s.add_edge(node, edge, target, {})

    # Removing the main step whose failure owns the recovery branch would make
    # the retained guard refer to the next, unrelated operation. Promotion
    # must reject that composition even with a passing-looking evaluation.
    unsafe_id = "expanded-parent:simplify-remove-guarded-step"
    unsafe_proposal = agent.s.add_node("ProcedureRevisionProposal", {
        "proposal_id": unsafe_id, "status": "unassessed_ablation_candidate",
        "revision_kind": "simplify_remove_step", "parent_procedure_id": "expanded-parent",
        "omitted_step_index": 1,
        "proposed_program_term": [main_program[0], main_program[2]],
        "proposed_role_program_term": revised_roles, "step_count": 2,
        "executable": False,
    })
    agent.s.add_edge(agent.ag, "has_procedure_revision_proposal", unsafe_proposal, {})
    agent.s.add_edge(unsafe_proposal, "revises_target_procedure", parent, {})
    unsafe_evaluation = agent.s.add_node("ProcedureRevisionEvaluation", {
        "evaluation_id": "simplify-removes-guarded-step-evaluation",
        "status": "held_out_evaluation_passed", "held_out_case_count": 3,
        "receipt_verified_history_count": 3,
        "target_context_pair": ("normal", "blocked-a", "blocked-b"),
        "transfer_partition_role": "target_held_out", "all_receipts_verified": True,
        "coverage_preserved": True, "constraints_preserved": True,
        "regression_count": 0, "false_activation_count": 0,
    })
    agent.s.add_edge(unsafe_proposal, "has_revision_evaluation", unsafe_evaluation, {})

    for _ in range(8):
        agent.s.tick(1000)
    assert agent.s.neighbours(unsafe_proposal, "produced_revision") == []
    versions = agent.s.neighbours(proposal, "produced_revision")
    planned_versions = [node for node in versions
                        if agent.attrs(node).get("evidence_status") ==
                        "receipt_verified_ablation_candidate"]
    promoted_versions = [node for node in versions
                         if agent.attrs(node).get("evidence_status") ==
                         "revision_held_out_receipts_verified"]
    assert len(planned_versions) == len(promoted_versions) == 1
    assert agent.attrs(planned_versions[0])["executable"] is False
    version = promoted_versions[0]
    version_attrs = agent.attrs(version)
    assert version_attrs["recovery_branch_step_index"] == 0
    assert version_attrs["recovery_branch_guard_state"] == "blocked"
    assert version_attrs["recovery_branch_resume_state"] == "inspected"
    assert version_attrs["recovery_branch_program_term"] == branch_program
    branch_steps = agent.s.neighbours(version, "has_recovery_branch_step")
    assert {agent.attrs(step)["branch_step_index"] for step in branch_steps} == {0, 1}
    assert {agent.attrs(step)["operation_key"] for step in branch_steps} == {
        "recover_item", "verify_recovery"}
    assert all(agent.attrs(step)["provenance"] ==
               "simplified_parent_branch_two_context_native_receipts"
               for step in branch_steps)
    assert len(agent.s.neighbours(branch_steps[0], "has_revision_step_evidence")) == 2


def test_family_generalizes_verified_timing_variation_but_preserves_unit_constraint():
    agent = _procedure_family_agent()
    _procedure_definition(agent, "fast-source", "fast-model", "fast-task",
                         [("probe", "a", "b", "joule", 1.0, 1.0),
                          ("finish", "b", "c", "joule", 1.0, 1.0)])
    _procedure_definition(agent, "slow-source", "slow-model", "slow-task",
                         [("read", "x", "y", "joule", 3.0, 2.0),
                          ("finish", "y", "z", "joule", 2.0, 1.0)])
    for _ in range(4):
        agent.s.tick(1000)
    families = agent.nodes("ProcedureProgramFamily")
    assert len(families) == 1
    witnessed_family_id = agent.attrs(families[0])["family_id"]

    _procedure_definition(agent, "variable-profile-target", "target-model", "target-task",
                         [("inspect", "p", "q", "joule", 5.0, 4.0),
                          ("finish", "q", "r", "joule", 4.0, 1.0)])
    for _ in range(4):
        agent.s.tick(1000)
    profile_bindings = [binding for binding in agent.nodes("ProcedureProgramBinding")
                        if agent.attrs(binding).get("target_procedure_id") ==
                        "variable-profile-target"]
    assert len(profile_bindings) == 1

    _procedure_definition(agent, "ambiguous-variable-profile-target", "third-target-model",
                         "third-target-task",
                         [("inspect", "p", "q", "joule", 5.0, 4.0),
                          ("finish", "q", "r", "joule", 4.0, 1.0),
                          ("inspect", "r", "s", "joule", 5.0, 4.0),
                          ("finish", "s", "t", "joule", 4.0, 1.0)])
    for _ in range(4):
        agent.s.tick(1000)
    assert not [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") ==
                "ambiguous-variable-profile-target" and
                agent.attrs(binding).get("family_id") == witnessed_family_id]

    _procedure_definition(agent, "wrong-unit-target", "other-target-model", "other-task",
                         [("inspect", "p", "q", "meter", 5.0, 4.0),
                          ("finish", "q", "r", "meter", 4.0, 1.0)])
    for _ in range(4):
        agent.s.tick(1000)
    assert not [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") == "wrong-unit-target" and
                agent.attrs(binding).get("family_id") == witnessed_family_id]

    _procedure_definition(agent, "wrong-effect-shape-target", "effect-target-model",
                         "effect-target-task",
                         [("inspect", "p", "q", "joule", 5.0, 4.0),
                          ("finish", "q", "r", "joule", 4.0, 1.0)],
                         effect_channels=2)
    for _ in range(4):
        agent.s.tick(1000)
    assert not [binding for binding in agent.nodes("ProcedureProgramBinding")
                if agent.attrs(binding).get("target_procedure_id") ==
                "wrong-effect-shape-target" and
                agent.attrs(binding).get("family_id") == witnessed_family_id]

    fixed_agent = _procedure_family_agent()
    for procedure_id, model_id, task_id, prefix in (
            ("fixed-source-a", "fixed-model-a", "fixed-task-a", "a"),
            ("fixed-source-b", "fixed-model-b", "fixed-task-b", "b")):
        _procedure_definition(fixed_agent, procedure_id, model_id, task_id,
                             [("probe", f"{prefix}0", f"{prefix}1", "joule", 1.0, 1.0),
                              ("finish", f"{prefix}1", f"{prefix}2", "joule", 1.0, 1.0)])
    for _ in range(4):
        fixed_agent.s.tick(1000)
    _procedure_definition(fixed_agent, "unwitnessed-profile-target", "fixed-target-model",
                         "fixed-target-task",
                         [("inspect", "p", "q", "joule", 5.0, 4.0),
                          ("finish", "q", "r", "joule", 4.0, 1.0)])
    for _ in range(4):
        fixed_agent.s.tick(1000)
    assert not [binding for binding in fixed_agent.nodes("ProcedureProgramBinding")
                if fixed_agent.attrs(binding).get("target_procedure_id") ==
                "unwitnessed-profile-target"]


def test_simplification_rejects_unlinked_opaque_ablation_receipts():
    agent = _procedure_family_agent()
    _procedure_definition(
        agent, "opaque-ablation-parent", "target-model", "training-task",
        [("prepare", "start", "ready", "unit"),
         ("locate", "ready", "done", "unit")])
    for context_id in ("opaque-context-a", "opaque-context-b"):
        evidence = agent.s.add_node("ProcedureAblationEvidence", {
            "evidence_id": f"opaque:{context_id}",
            "procedure_id": "opaque-ablation-parent", "target_model_id": "target-model",
            "omitted_step_index": 0, "task_context_id": context_id,
            "entry_state_key": "start", "goal_state_key": "done",
            "goal_status": "succeeded", "constraints_preserved": True,
            "status": "receipt_verified_success", "receipt_id": f"opaque-receipt:{context_id}",
        })
        agent.s.add_edge(agent.ag, "has_procedure_ablation_evidence", evidence, {})
    for _ in range(5):
        agent.s.tick(1000)
    assert not [proposal for proposal in agent.nodes("ProcedureRevisionProposal")
                if agent.attrs(proposal).get("revision_kind") == "simplify_remove_step"]


def test_simplification_rejects_ablation_with_unlinked_intermediate_receipt():
    agent = _procedure_family_agent()
    _procedure_definition(
        agent, "partial-trace-parent", "target-model", "training-task",
        [("prepare", "start", "ready", "unit"),
         ("locate", "ready", "done", "unit")])
    for context_id in ("partial-context-a", "partial-context-b"):
        request_id = f"partial-request:{context_id}"
        terminal_receipt = f"partial-terminal:{context_id}"
        action = agent.s.add_node("ActionRequest", {
            "request_id": request_id, "status": "emitted", "source_epoch": 12.0,
            "action_key": "locate", "sink_route": "partial_fixture:locate",
            "sink_receipt_id": terminal_receipt, "expected_state_key": "done",
        })
        authorization = agent.s.add_node("ActionAuthorization", {
            "status": "consumed", "request_id": request_id, "source_epoch": 12.0,
            "action_key": "locate", "sink_route": "partial_fixture:locate",
        })
        observation = agent.s.add_node("ProcedureActionObservation", {
            "status": "verified", "action_request_id": request_id,
            "source_epoch": 12.0, "sink_receipt_id": terminal_receipt,
            "observed_state_key": "done",
        })
        agent.s.add_edge(action, "has_action_authorization", authorization, {})
        agent.s.add_edge(action, "has_procedure_action_observation", observation, {})
        evidence = agent.s.add_node("ProcedureAblationEvidence", {
            "evidence_id": f"partial:{context_id}",
            "procedure_id": "partial-trace-parent", "target_model_id": "target-model",
            "omitted_step_index": 0, "task_context_id": context_id,
            "entry_state_key": "start", "goal_state_key": "done",
            "goal_status": "succeeded", "constraints_preserved": True,
            "status": "receipt_verified_success", "receipt_id": terminal_receipt,
            "receipt_ids": [f"missing-intermediate:{context_id}", terminal_receipt],
            "terminal_action_request_id": request_id,
        })
        agent.s.add_edge(agent.ag, "has_procedure_ablation_evidence", evidence, {})
        agent.s.add_edge(evidence, "has_terminal_action_request", action, {})
        agent.s.add_edge(evidence, "has_ablation_action", action, {})
    for _ in range(6):
        agent.s.tick(1000)
    assert not [proposal for proposal in agent.nodes("ProcedureRevisionProposal")
                if agent.attrs(proposal).get("revision_kind") == "simplify_remove_step"]
