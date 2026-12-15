"""Regression coverage for shared actionable-route panel concerns."""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from substrate.world_adapter import WorldAdapter
from substrate.boot_all import load_all_seeds
from substrate_rs import NodeID
from domains.conversation_panel_ingest import ingest


def _adapter():
    adapter = WorldAdapter(seeds=())
    load_all_seeds(adapter)
    return adapter


def _report(batch: int, *, route: str = "bulk_conversation_intent_preservation",
            dimensions: int = 4) -> dict:
    return {
        "schema": "jabberwock_bulk_conversation_panel.v5",
        "checkpoint_sha256": f"{batch:064x}",
        "evaluator_revision": "shared-route-regression-v1",
        "cases": [{
            "dimension": f"conversation task family {index}",
            "prompt": f"Please complete task {index}.",
            "reply": "I hear that request: filed",
            "passed": False,
            "failure": "requested task was not completed",
            "dispatch_trace": {
                "parse": {"communication_route": route},
            },
        } for index in range(dimensions)],
    }


def test_shared_actionable_route_concern_tracks_fresh_recurrence_and_resolution():
    adapter = _adapter()
    first = ingest(adapter, _report(1))
    first_batch = NodeID(first["batch_id"])
    shared_id = next(
        concern_id for concern_id in first["concern_ids"]
        if adapter.s.node(NodeID(concern_id))["attrs"].get(
            "evaluation_dimension") == "cross-family actionable request routing")
    shared = NodeID(shared_id)

    assert sum(int(node.value) == shared_id for node in
               adapter.inner.neighbours(first_batch, "produced_concern")) == 1
    grounded = [case for case in adapter.inner.neighbours(first_batch, "contains_case")
                if any(int(node.value) == shared_id for node in
                       adapter.inner.neighbours(case, "grounds_self_concern"))]
    assert len(grounded) == 4

    duplicate = ingest(adapter, _report(1))
    assert duplicate["duplicate"] is True
    assert sum(int(node.value) == shared_id for node in
               adapter.inner.neighbours(first_batch, "produced_concern")) == 1

    ingest(adapter, _report(2))
    assert adapter.s.node(shared)["attrs"]["evaluation_recurrence_count"] == 2

    resolved = ingest(adapter, _report(3, dimensions=3))
    resolved_batch_id = resolved["batch_id"]
    assert adapter.s.node(shared)["attrs"]["status"] == "resolved"
    stale_duplicate = ingest(adapter, _report(1))
    assert stale_duplicate["duplicate"] is True
    assert adapter.s.node(shared)["attrs"]["status"] == "resolved"
    assert adapter.s.node(shared)["attrs"]["latest_evaluation_batch_id"] == resolved_batch_id

    negative_control = ingest(
        adapter, _report(4, route="decision_context_repair_graph"))
    assert not any(
        adapter.s.node(NodeID(concern_id))["attrs"].get("evaluation_dimension")
        == "cross-family actionable request routing"
        for concern_id in negative_control["concern_ids"])
