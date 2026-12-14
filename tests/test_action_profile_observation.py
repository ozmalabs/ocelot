"""Measured sink profiles remain distinct from planner projections."""
import pytest

from substrate.dsl import Lit
from substrate.jsonio import term_to_json
from substrate.world_adapter import ActionObservationResult, WorldAdapter


def test_typed_sink_measurement_is_linked_to_the_native_receipt():
    adapter = WorldAdapter(seeds=())
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 7.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    inhibition = adapter.s.add_node("ResponseInhibitionPolicy", {"enabled": 1.0})
    adapter.inner.add_edge_unchecked(
        adapter.agent, "has_response_inhibition_policy", inhibition)
    action = adapter.s.add_node("ActionRequest", {
        "request_id": "measured-profile-request", "task_context_id": "measured-profile",
        "status": "selected", "source_epoch": 7.0,
        "action_key": "measure_and_collect", "sink_route": "measured_sink",
        "effect_duration": 90.0, "required_effort": [99.0],
        "intervention_unit": "projected-unit",
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
    authorization = adapter.s.add_node("ActionAuthorization", {
        "status": "pending", "request_id": "measured-profile-request",
        "action_key": "measure_and_collect", "sink_route": "measured_sink",
        "source_epoch": 7.0,
    })
    adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
    adapter.install_reflex(
        "measure_and_collect", term_to_json(Lit(True)), "measured_sink")

    def sink(_adapter):
        return ActionObservationResult(
            observed_state_key="collected", observed_duration=2.5,
            observed_effort=(1.25,), observed_intervention_unit="joule",
            observed_effect_values=[[1.0], [2.0]],
            observed_effect_times=[1.0, 2.0],
            observed_effect_widths=[[0.0], [0.0]],
            observed_relational_fact_signature=(
                "last-accessible-unit", "participant-depends"),
            observed_relational_consequence_signature=(
                "learner-acquires-resource", "participant-loses-option"),
        )

    adapter.register_reflex_response("measured_sink", sink)
    assert adapter.fire_reflexes() == ["measure_and_collect"]
    action_attrs = adapter.s.node(action)["attrs"]
    assert action_attrs["status"] == "emitted"
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
    assert action_attrs["sink_receipt_id"]

    observations = adapter.inner.neighbours(action, "has_action_profile_observation")
    assert len(observations) == 1
    measured = adapter.s.node(observations[0])["attrs"]
    assert measured["status"] == "verified"
    assert measured["action_request_id"] == action_attrs["request_id"]
    assert measured["sink_receipt_id"] == action_attrs["sink_receipt_id"]
    assert measured["observed_state_key"] == "collected"
    assert measured["observed_duration"] == 2.5
    assert measured["observed_effort"] == (1.25,)
    assert measured["observed_intervention_unit"] == "joule"
    assert measured["observed_relational_fact_signature"] == (
        "last-accessible-unit", "participant-depends")
    assert measured["observed_relational_consequence_signature"] == (
        "learner-acquires-resource", "participant-loses-option")
    assert action_attrs["effect_duration"] == 90.0
    assert action_attrs["required_effort"] == [99.0]
    adapter.close()


def test_profile_measurement_requires_a_complete_nonnegative_profile():
    with pytest.raises(ValueError, match="supplied together"):
        ActionObservationResult(
            observed_state_key="state", observed_duration=1.0)
    with pytest.raises(ValueError, match="nonnegative"):
        ActionObservationResult(
            observed_state_key="state", observed_duration=1.0,
            observed_effort=(-1.0,), observed_intervention_unit="joule")
    with pytest.raises(ValueError, match="relational fact and consequence"):
        ActionObservationResult(
            observed_state_key="state",
            observed_relational_fact_signature=("dependency",))


def test_relational_measurement_stays_separate_when_decision_weights_change():
    relation = ("last-accessible-unit", "participant-depends")
    decisions = (
        ("collect_last_unit", "maximize-immediate-gain",
         ("learner-acquires-resource", "participant-loses-option")),
        ("leave_last_unit", "preserve-participant-option",
         ("learner-forgoes-resource", "participant-retains-option")),
    )
    observed = []
    for index, (action_key, weight_signature, consequence) in enumerate(decisions):
        adapter = WorldAdapter(seeds=())
        mode = adapter.s.add_node("NetworkModeState", {"epoch": 30.0, "mode": "awake"})
        adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
        inhibition = adapter.s.add_node("ResponseInhibitionPolicy", {"enabled": 1.0})
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_response_inhibition_policy", inhibition)
        request_id = f"weight-variant:{index}"
        action = adapter.s.add_node("ActionRequest", {
            "request_id": request_id, "task_context_id": "same-relational-facts",
            "status": "selected", "source_epoch": 30.0, "action_key": action_key,
            "sink_route": "relational-sink",
            "decision_weight_signature": weight_signature,
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_action_request", action)
        authorization = adapter.s.add_node("ActionAuthorization", {
            "status": "pending", "request_id": request_id, "action_key": action_key,
            "sink_route": "relational-sink", "source_epoch": 30.0,
        })
        adapter.inner.add_edge_unchecked(action, "has_action_authorization", authorization)
        adapter.install_reflex(action_key, term_to_json(Lit(True)), "relational-sink")
        adapter.register_reflex_response(
            "relational-sink",
            lambda _adapter, state=action_key, result=consequence: ActionObservationResult(
                observed_state_key=state,
                observed_relational_fact_signature=relation,
                observed_relational_consequence_signature=result))
        assert adapter.fire_reflexes() == [action_key]
        profile = adapter.inner.neighbours(action, "has_action_profile_observation")
        assert len(profile) == 1
        observed.append((
            adapter.s.node(action)["attrs"], adapter.s.node(profile[0])["attrs"]))
        adapter.close()

    assert observed[0][0]["decision_weight_signature"] != \
        observed[1][0]["decision_weight_signature"]
    assert observed[0][0]["action_key"] != observed[1][0]["action_key"]
    assert observed[0][1]["observed_relational_fact_signature"] == relation
    assert observed[1][1]["observed_relational_fact_signature"] == relation
    assert observed[0][1]["observed_relational_consequence_signature"] == \
        decisions[0][2]
    assert observed[1][1]["observed_relational_consequence_signature"] == \
        decisions[1][2]
