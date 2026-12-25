"""Disposable investigator inputs. OCELOT_TEST_LIVE_STATE=1 adds operator checks."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest


requires_live_state = pytest.mark.skipif(
    os.environ.get("OCELOT_TEST_LIVE_STATE") != "1",
    reason="set OCELOT_TEST_LIVE_STATE=1 for operator compatibility")


def _consumer_rule():
    from scripts import ocelot_autonomous_self_repair as repair
    from substrate.world_adapter import WorldAdapter
    from tools.build_autonomous_self_repair_seed import _rule_text

    # Evaluate the actual template in a separate graph so no repair machinery
    # or training inputs appear in the ordinary worker under test.
    source = WorldAdapter(seeds=("autonomous_self_repair",))
    try:
        template, = source.s.nodes("RuleShapeTemplate")
        schema = source.s.add_node("RepairObservationSchema", repair._schema_contract())
        return json.loads(source.inner.evaluate(
            _rule_text("template", "schema", "derived"),
            {"template": template, "schema": schema}))
    finally:
        source.close()


@pytest.fixture(scope="module", params=["disposable", pytest.param("live", marks=requires_live_state)])
def worker_checkpoint(request, tmp_path_factory):
    if request.param == "live":
        root = (Path.home() / ".local/state/ocelot-independent-worker").resolve()
        manifest = json.loads((root / "commit.json").read_text(encoding="utf-8"))
        path = (root / manifest["active_checkpoint"]).resolve()
        assert path.is_relative_to(root)
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == manifest["checkpoint_sha256"]
        return data

    from scripts import ocelot_autonomous_self_repair as repair
    from scripts import ocelot_independent_worker as worker
    from substrate.world_adapter import WorldAdapter

    # Supply the two previously adopted mappings as fixed preconditions.
    # The investigator tests exercise their reuse and withdrawal, not training.
    mappings = [
        {"mapping_key": f"map:{word}", "connective": word, "kind": "derived",
         "earlier_attr": earlier, "later_attr": later,
         "provenance": "graph_contrast_antiunify"}
        for word, earlier, later in (("after", "clause_b", "clause_a"),
                                     ("before", "clause_a", "clause_b"))]
    rule = _consumer_rule()
    agent = WorldAdapter(seeds=worker.SEEDS)
    try:
        worker.configure_worker_policies(agent)
        worker._settle_rules(agent)
        repair._install_candidate_graph(agent, rule=rule, mappings=mappings)
        path = tmp_path_factory.mktemp("causal-worker") / "parent.save"
        agent.save(str(path))
        return path.read_bytes()
    finally:
        agent.close()
