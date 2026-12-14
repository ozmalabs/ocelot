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
