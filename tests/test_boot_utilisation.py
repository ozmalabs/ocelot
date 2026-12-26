"""What the shipped profiles actually install on the native substrate."""
from collections import Counter
from importlib import import_module
import json

import pytest

from substrate.boot_profiles import boot_cognition_on
from substrate.seed_loader import SEED_DIR


@pytest.mark.parametrize("seed_id", [
    "invention_operator_authorship", "recursive_process_improvement",
    "process_lifting", "open_process_search",
])
def test_shipped_process_manifest_matches_generator(seed_id):
    generator = import_module(f"scripts.gen_{seed_id}_seed")
    actual = json.loads((SEED_DIR / f"{seed_id}.json").read_bytes())
    assert actual == generator.build()


def test_cognition_profile_has_one_consumer_per_rule_name_and_both_power_operations():
    world = boot_cognition_on()
    try:
        names = Counter(rule["name"] for rule in world.inner.export_rules())
        assert {name: n for name, n in names.items() if n != 1} == {}
        assert names["ops_record_recursive_power_2_attempt"] == 1
        assert names["ops_record_recursive_power_3_attempt"] == 1
        assert names["ioa_build_graph_authored_operator_candidate"] == 1
        assert names["pl_bind_scope_to_selected_main_procedure_action"] == 1
        assert names["pl_bind_scope_to_selected_recovery_action"] == 1
        # The profile opts in to proposal authorship, with human approval.
        # Its disabled template must remain available without a second writer.
        policies = [world.s.node(n)["attrs"]
                    for n in world.s.nodes("InventionOperatorAuthorshipPolicy")]
        assert sorted(p["enabled"] for p in policies) == [0, 1]
        assert all(p["human_gate"] == 1 for p in policies)
        for kind in ("RecursiveProcessImprovementPolicy", "OpenProcessSearchPolicy",
                     "ProcessLiftingPolicy"):
            policy, = world.s.nodes(kind)
            assert not world.s.node(policy)["attrs"]["enabled"]
    finally:
        world.close()
