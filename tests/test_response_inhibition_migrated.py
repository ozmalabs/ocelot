"""G3.1 contract fixtures; graph/runtime enforcement belongs to G3.2/G3.3."""
from __future__ import annotations

from dataclasses import dataclass
import json

import pytest

from substrate_rs import _native
from scripts.gen_response_inhibition_seed import OUT, build_seed
from substrate.dsl import Lit
from substrate.jsonio import term_to_json
from substrate.world_adapter import WorldAdapter


@dataclass
class Request:
    request_id: str
    epoch: int
    status: str = "proposed"
    authorization_id: str | None = None
    sink_receipt_id: str | None = None
    terminal_reason: str | None = None


def _commit(request: Request, events: list[tuple[str, str, int]]) -> str:
    """Small contract oracle: resolve same-epoch stop before consuming go."""
    if request.status in {"withheld", "emitted"}:
        return request.status
    matching = [(kind, identity) for kind, identity, epoch in events
                if identity == request.request_id and epoch == request.epoch]
    if any(kind == "stop" for kind, _ in matching):
        request.status = "withheld"
        request.authorization_id = None
        request.terminal_reason = "stop_before_commit"
        return request.status
    if not any(kind == "go" for kind, _ in matching):
        request.status = "withheld"
        request.terminal_reason = "missing_authorization"
        return request.status
    request.authorization_id = f"auth:{request.request_id}:{request.epoch}"
    request.sink_receipt_id = f"sink:{request.request_id}:{request.epoch}"
    request.status = "emitted"
    return request.status


def test_stop_before_emit_withholds():
    request = Request("move-1", 4, status="selected")
    assert _commit(request, [("stop", "move-1", 4), ("go", "move-1", 4)]) == "withheld"
    assert request.authorization_id is None
    assert request.sink_receipt_id is None
    assert request.terminal_reason == "stop_before_commit"


def test_go_executes_once():
    request = Request("move-2", 4, status="selected")
    events = [("go", "move-2", 4)]
    assert _commit(request, events) == "emitted"
    receipt = request.sink_receipt_id
    assert _commit(request, events) == "emitted"
    assert request.sink_receipt_id == receipt
    assert request.authorization_id == "auth:move-2:4"


def test_late_stop_reports_already_emitted():
    request = Request("move-3", 4, status="selected")
    assert _commit(request, [("go", "move-3", 4)]) == "emitted"
    receipt = request.sink_receipt_id
    result = "already_emitted" if request.status == "emitted" else _commit(
        request, [("stop", "move-3", 4)])
    assert result == "already_emitted"
    assert request.sink_receipt_id == receipt


def test_same_epoch_stop_wins():
    outcomes = []
    for events in (
        [("stop", "move-4", 8), ("go", "move-4", 8)],
        [("go", "move-4", 8), ("stop", "move-4", 8)],
    ):
        request = Request("move-4", 8, status="selected")
        outcomes.append(_commit(request, events))
        assert request.sink_receipt_id is None
    assert outcomes == ["withheld", "withheld"]


def _native_graph(enabled=True):
    substrate = _native.Substrate()
    agent = substrate.add_node("Agent", {})
    summary = substrate.load_seed_manifest(build_seed(), agent)
    assert summary.get("rules_skipped") == [], summary
    policy = substrate.nodes("ResponseInhibitionPolicy")[0]
    substrate.set_attr(policy, "enabled", 1.0 if enabled else 0.0)
    return substrate, agent


def _tick(substrate):
    for _ in range(20):
        if not substrate.run_rules(1000):
            return
    raise AssertionError("response inhibition did not reach a fixpoint")


def _request(substrate, agent, *, status="selected", epoch=4, action_key="advance", sink_route="count"):
    request = substrate.add_node("ActionRequest", {
        "request_id": "move-native", "source_epoch": float(epoch),
        "action_key": action_key, "status": status,
    })
    substrate.add_edge(agent, "has_action_request", request)
    authorization = substrate.add_node("ActionAuthorization", {
        "authorization_id": "auth-native", "status": "pending",
        "request_id": "move-native", "source_epoch": float(epoch),
        "action_key": action_key, "sink_route": sink_route,
    })
    substrate.add_edge(request, "has_action_authorization", authorization)
    stop = substrate.add_node("ActionStopEvent", {
        "request_id": "move-native", "source_epoch": float(epoch), "status": "pending",
    })
    substrate.add_edge(request, "has_action_stop", stop)
    return request, authorization, stop


def test_native_stop_withholds_and_revokes_authorization():
    substrate, agent = _native_graph()
    request, authorization, stop = _request(substrate, agent)
    _tick(substrate)
    assert substrate.node(request)["attrs"]["status"] == "withheld"
    assert substrate.node(request)["attrs"]["terminal_reason"] == "stop_before_commit"
    assert substrate.node(stop)["attrs"]["status"] == "withheld"
    assert substrate.node(authorization)["attrs"]["status"] == "revoked"


def test_late_stop_records_already_emitted_without_rewriting_request():
    substrate, agent = _native_graph()
    request, _authorization, stop = _request(substrate, agent, status="emitted")
    _tick(substrate)
    assert substrate.node(request)["attrs"]["status"] == "emitted"
    assert substrate.node(stop)["attrs"]["status"] == "already_emitted"
    assert substrate.node(stop)["attrs"]["terminal_reason"] == "effect_already_committed"


def test_withheld_cannot_rearm_from_same_request():
    substrate, agent = _native_graph()
    request, authorization, _stop = _request(substrate, agent, status="withheld")
    substrate.set_attr(authorization, "status", "pending")
    _tick(substrate)
    assert substrate.node(request)["attrs"]["status"] == "withheld"
    assert substrate.node(authorization)["attrs"]["status"] == "revoked"


def test_default_off_parity():
    substrate, agent = _native_graph(enabled=False)
    request, authorization, stop = _request(substrate, agent)
    before = (substrate.node(request)["attrs"].copy(),
              substrate.node(authorization)["attrs"].copy(),
              substrate.node(stop)["attrs"].copy())
    _tick(substrate)
    after = (substrate.node(request)["attrs"].copy(),
             substrate.node(authorization)["attrs"].copy(),
             substrate.node(stop)["attrs"].copy())
    assert after == before


def test_stale_stop_does_not_withhold_current_epoch():
    substrate, agent = _native_graph()
    request, authorization, stop = _request(substrate, agent, epoch=5)
    substrate.set_attr(stop, "source_epoch", 4.0)
    _tick(substrate)
    assert substrate.node(request)["attrs"]["status"] == "selected"
    assert substrate.node(authorization)["attrs"]["status"] == "pending"
    assert substrate.node(stop)["attrs"]["status"] == "pending"


def test_generator_reproduces_seed():
    assert json.loads(OUT.read_text()) == build_seed()


def _world_case(*, stopped=False):
    adapter = WorldAdapter(seeds=())
    summary = adapter.inner.load_seed_manifest(build_seed(), adapter.agent)
    assert summary.get("rules_skipped") == [], summary
    policy = adapter.s.nodes("ResponseInhibitionPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 4.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    request, authorization, stop = _request(adapter.s._inner, adapter.agent, status="authorized", epoch=4)
    if not stopped:
        adapter.inner.remove_edge(request, "has_action_stop", stop)
    log = []
    adapter.register_reflex_response("count", lambda _adapter: log.append("sink"))
    reflex = adapter.install_reflex("advance", term_to_json(Lit(True)), "count")
    return adapter, request, authorization, stop, reflex, log


def test_native_sink_never_receives_stopped_action():
    adapter, request, authorization, _stop, _reflex, log = _world_case(stopped=True)
    adapter.fire_reflexes()
    assert log == []
    assert adapter.s.node(request)["attrs"]["status"] == "withheld"
    assert adapter.s.node(authorization)["attrs"]["status"] == "revoked"


def test_same_epoch_stop_wins_at_sink():
    adapter, request, _authorization, stop, _reflex, log = _world_case(stopped=True)
    adapter.fire_reflexes()
    assert log == []
    assert adapter.s.node(request)["attrs"]["source_epoch"] == adapter.s.node(
        adapter.inner.neighbours(adapter.agent, "has_network_mode_state")[0])["attrs"]["epoch"]
    assert adapter.s.node(stop)["attrs"]["status"] == "withheld"


def test_sink_idempotence():
    adapter, request, authorization, _stop, _reflex, log = _world_case(stopped=False)
    adapter.fire_reflexes()
    adapter.fire_reflexes()
    assert log == ["sink"]
    assert adapter.s.node(request)["attrs"]["status"] == "emitted"
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
    assert adapter.s.node(request)["attrs"]["sink_receipt_id"].startswith("reflex-sink:advance:")


def test_sink_failure_consumes_authorization_without_retry():
    adapter, request, authorization, _stop, _reflex, _log = _world_case(stopped=False)

    def fail(_adapter):
        raise RuntimeError("sink failure")

    adapter.register_reflex_response("count", fail)
    try:
        adapter.fire_reflexes()
    except RuntimeError:
        pass
    else:
        raise AssertionError("sink exception must propagate")
    assert adapter.s.node(request)["attrs"]["status"] == "emission_failed"
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"


def test_required_authority_scope_is_checked_at_native_dispatch_boundary():
    adapter, request, authorization, _stop, _reflex, log = _world_case(stopped=False)
    adapter.inner.set_attr(request, "authority_scope_required", True)
    adapter.inner.set_attr(request, "authority_scope_token", "control:arm")
    adapter.inner.set_attr(authorization, "authority_scope_token", "control:arm")
    scope = adapter.s.add_node("ControlAuthorityScope", {
        "scope_id": "control-arm", "scope_token": "control:arm",
    })
    assert adapter.fire_reflexes() == ["advance"]
    assert log == ["sink"]
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
    assert adapter.inner.neighbours(request, "has_authority_scope") == [scope]
    adapter.close()


def test_required_authority_scope_withholds_missing_or_mismatched_authorization():
    for request_scope, authorization_scope, expected_reason, ambiguous_auth, scope_mode in (
            (None, "control:arm", "missing_authority_scope", False, "missing"),
            ("control:arm", None, "invalid_authorization", False, "matched"),
            ("control:arm", "control:leg", "invalid_authorization", False, "matched"),
            ("control:arm", "control:arm", "invalid_authorization", True, "matched"),
            ("control:arm", "control:arm", "unresolved_authority_scope", False, "missing"),
            ("control:arm", "control:arm", "unresolved_authority_scope", False, "duplicate")):
        adapter, request, authorization, _stop, _reflex, log = _world_case(stopped=False)
        adapter.inner.set_attr(request, "authority_scope_required", True)
        if request_scope is not None:
            adapter.inner.set_attr(request, "authority_scope_token", request_scope)
            if scope_mode != "missing":
                adapter.s.add_node("ControlAuthorityScope", {
                    "scope_id": "control-arm", "scope_token": request_scope,
                })
            if scope_mode == "duplicate":
                adapter.s.add_node("ControlAuthorityScope", {
                    "scope_id": "control-arm-duplicate", "scope_token": request_scope,
                })
        if authorization_scope is not None:
            adapter.inner.set_attr(authorization, "authority_scope_token", authorization_scope)
        if ambiguous_auth:
            duplicate = adapter.s.add_node("ActionAuthorization", {
                "status": "pending", "request_id": "move-native",
                "source_epoch": 4.0, "action_key": "advance", "sink_route": "count",
                "authority_scope_token": "control:arm",
            })
            adapter.inner.add_edge_unchecked(request, "has_action_authorization", duplicate)
        else:
            duplicate = None
        assert adapter.fire_reflexes() == []
        assert log == []
        attrs = adapter.s.node(request)["attrs"]
        assert attrs["status"] == "withheld"
        assert attrs["terminal_reason"] == expected_reason
        assert adapter.s.node(authorization)["attrs"]["status"] == "revoked"
        if duplicate is not None:
            assert adapter.s.node(duplicate)["attrs"]["status"] == "revoked"
        assert adapter.inner.neighbours(request, "has_authority_scope") == []
        adapter.close()


def _world_action_case(*, stopped=False):
    adapter = WorldAdapter(seeds=())
    adapter.inner.load_seed_manifest(build_seed(), adapter.agent)
    policy = adapter.s.nodes("ResponseInhibitionPolicy")[0]
    adapter.inner.set_attr(policy, "enabled", 1.0)
    mode = adapter.s.add_node("NetworkModeState", {"epoch": 4.0, "mode": "awake"})
    adapter.inner.add_edge_unchecked(adapter.agent, "has_network_mode_state", mode)
    request, authorization, stop = _request(
        adapter.s._inner, adapter.agent, status="authorized", epoch=4,
        action_key="move", sink_route="world.apply_action")
    if not stopped:
        adapter.inner.remove_edge(request, "has_action_stop", stop)
    calls = []
    world = {"apply_action": lambda sub, ctx, action: (calls.append(action) or sub, ctx)}
    return adapter, request, authorization, world, calls


def test_world_action_sink_never_receives_stopped_action():
    adapter, request, authorization, world, calls = _world_action_case(stopped=True)
    assert adapter._apply_world_action_at_sink(world, object(), {}, "move") is None
    assert calls == []
    assert adapter.s.node(request)["attrs"]["status"] == "withheld"
    assert adapter.s.node(authorization)["attrs"]["status"] == "revoked"


def test_world_action_sink_consumes_once_and_records_receipt():
    adapter, request, authorization, world, calls = _world_action_case()
    adapter._apply_world_action_at_sink(world, object(), {}, "move")
    assert calls == ["move"]
    attrs = adapter.s.node(request)["attrs"]
    assert attrs["status"] == "emitted"
    assert attrs["sink_receipt_id"].startswith("world-sink:move:")
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
    adapter._apply_world_action_at_sink(world, object(), {}, "move")
    assert calls == ["move"]


@pytest.mark.parametrize("route", ["world", "reflex"])
@pytest.mark.parametrize("succeeded", [True, False])
def test_rendered_request_identity_survives_native_sink_completion(route, succeeded):
    # Planner IDs come from StringConcat, which produces Surface(Text).
    # Round-tripping through Python would silently turn them into interned Str.
    if route == "world":
        adapter, request, auth, _, _ = _world_action_case()
        action_key = "move"
    else:
        adapter, request, auth, _, reflex, _ = _world_case()
        action_key = "advance"
    try:
        inner = adapter.inner
        def render(*parts):
            return {"__term__": {"type": "StringConcat", "parts": [
                {"type": "Lit", "value": part} for part in parts]}}
        summary = inner.load_seed_manifest({"rules": [{
            "name": "render_request", "area": "test", "order": 0,
            "match": [["req", "has_action_authorization", "auth"]],
            "where": {"type": "Lit", "value": True},
            "effects": [["set_attr", "req", "request_id", render("move-", "native")],
                        ["set_attr", "req", "action_key", render(action_key, "")]],
        }]}, adapter.agent)
        assert summary["rules"] == 1
        assert inner.run_rules(1) == 1
        if route == "world":
            assert inner.authorize_action_emission(
                adapter.agent.value, action_key, "world.apply_action") == (True, "move-native")
            def finish(ok):
                inner.complete_action_emission(adapter.agent.value, "move-native", ok)
        else:
            assert inner.authorize_reflex_emission(adapter.agent.value, reflex.value)
            def finish(ok):
                inner.complete_reflex_emission(adapter.agent.value, reflex.value, ok)
        finish(succeeded)
        finish(not succeeded)
        attrs = adapter.s.node(request)["attrs"]
        assert adapter.s.node(auth)["attrs"]["status"] == "consumed"
        assert attrs["status"] == ("emitted" if succeeded else "emission_failed")
        if succeeded:
            assert attrs["sink_receipt_id"] == f"{route}-sink:{action_key}:move-native:4"
        else:
            assert "sink_receipt_id" not in attrs
    finally:
        adapter.close()


def test_ambiguous_completion_cannot_credit_either_request():
    adapter, request, _, _, _ = _world_action_case()
    try:
        inner = adapter.inner
        agent = adapter.agent.value
        assert inner.authorize_action_emission(
            agent, "move", "world.apply_action") == (True, "move-native")
        duplicate = adapter.s.add_node("ActionRequest", adapter.s.node(request)["attrs"])
        inner.add_edge_unchecked(adapter.agent, "has_action_request", duplicate)
        inner.complete_action_emission(agent, "move-native", True)
        for node in (request, duplicate):
            assert "sink_receipt_id" not in adapter.s.node(node)["attrs"]
    finally:
        adapter.close()


def test_world_action_sink_failure_is_terminal():
    adapter, request, authorization, world, _calls = _world_action_case()
    def fail(_sub, _ctx, _action):
        raise RuntimeError("world sink failure")
    world["apply_action"] = fail
    try:
        adapter._apply_world_action_at_sink(world, object(), {}, "move")
    except RuntimeError as exc:
        assert str(exc) == "world sink failure"
    else:
        raise AssertionError("world sink failure must propagate")
    assert adapter.s.node(request)["attrs"]["status"] == "emission_failed"
    assert adapter.s.node(authorization)["attrs"]["status"] == "consumed"
