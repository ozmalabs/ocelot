"""What the shipped profiles actually install on the native substrate."""
from collections import Counter
from contextlib import closing
from importlib import import_module
import json
from pathlib import Path

import pytest

from substrate.boot_profiles import boot_cognition_on
from substrate.seed_installation import agent_installs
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


def test_small_chat_profile_retains_its_providers_and_replies_after_restart(tmp_path):
    from scripts import jabberwock_daemon as daemon
    from substrate.boot_profiles import CHAT_SEEDS

    def inventory(world):
        providers = agent_installs(world.s, world.agent)
        assert set(CHAT_SEEDS) <= set(providers)
        assert {"faculty_lessons", "psychology"} <= set(providers)
        names = world.inner.rule_names()
        assert len(names) == len(set(names))
        assert "reply_to_adjacency_pair" in names
        return set(providers), names

    world, source = daemon.boot(tmp_path, "chat", strict_profile=True)
    with closing(world):
        assert source == "seeds"
        reply = world.converse("Hello.")
        receipt, = world.s.nodes("ProductionGateReceipt")
        evidence = world.s.node(receipt)["attrs"]
        assert evidence["status"] == "released" and evidence["surface"] == reply
        assert evidence["semantic_event"] == "greeting"
        expected = inventory(world)
        counts = world.s.node_count(), world.s.edge_count()
        daemon.checkpoint(world, tmp_path, keep=2)
    world, source = daemon.boot(tmp_path, "chat", strict_profile=True)
    with closing(world):
        assert source == "checkpoint"
        assert inventory(world) == expected
        assert (world.s.node_count(), world.s.edge_count()) == counts
        assert world.converse("Hello.") == reply
        thanks = world.converse("Thank you.")
        assert any(world.s.node(node)["attrs"].get("surface") == thanks
                   for node in world.s.nodes("ProductionGateReceipt"))
        assert inventory(world) == expected
        reply = world.converse("The sky is blue.")
        assert any(world.s.node(n)["attrs"].get("surface") == reply
                   and world.s.node(n)["attrs"].get("semantic_intent")
                   == "acknowledge_receipt_without_endorsement"
                   for n in world.s.nodes("ProductionGateReceipt"))
        assert not world.inner.neighbours(world._last_turn_inbound, "asserted_as_fact")


def test_supervisor_tracks_only_its_own_rules_and_grammar_and_preserves_ablation():
    from scripts import jabberwock_daemon as daemon
    from substrate.seed_installation import rule_slot_owners
    from substrate.seed_loader import manifest_for
    from substrate.world_adapter import WorldAdapter

    sid = "cognitive_scheduler"
    manifest = manifest_for(sid)
    with closing(WorldAdapter(seeds=())) as world:
        assert daemon._ensure_supervisory_scheduler(world) == len(manifest["rules"])
        assert set(agent_installs(world.s, world.agent)) == {sid}
        rules = world.inner.rule_names()
        assert rule_slot_owners(world.s, rules) == dict.fromkeys(range(len(rules)), sid)
        grammar = world.inner.grammar_to_json()
        assert len(grammar["productions"]) == len(manifest["productions"])
        assert world.inner.remove_rule(0)
        daemon._reconcile_checkpoint_seeds(world, {sid})
        assert daemon._ensure_supervisory_scheduler(world) == 0
        assert world.inner.rule_names() == rules
        assert not world.inner.export_rules_named([rules[0]])
        assert world.inner.grammar_to_json() == grammar


@pytest.mark.parametrize("partial", [False, True])
def test_missing_chat_layer_recovered_without_duplicate_restoration(partial):
    from scripts import jabberwock_daemon as daemon
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter()) as world:
        assert "reply_to_adjacency_pair" not in world.inner.rule_names()
        if partial:
            world.enable_replies()
        for _ in range(2):
            scope = daemon._native_checkpoint_scope(world, "chat")
            assert set(daemon.CHAT_SEEDS) <= scope == set(agent_installs(world.s, world.agent))
            assert world.inner.rule_names().count("reply_to_adjacency_pair") == 1


def test_checkpoint_reads_once_and_keeps_generated_rules_separate_from_nodes(tmp_path, monkeypatch):
    from scripts import jabberwock_daemon as daemon
    from substrate import seed_loader
    from substrate.world_adapter import WorldAdapter

    monkeypatch.setattr(seed_loader, "SEED_DIR", tmp_path)
    (tmp_path / "generated").mkdir()
    for name in ("selected", "outside", "optional", "generated/learnt"):
        sid = name.split("/")[-1]
        manifest = {
            "id": sid, "self_load_only": sid == "optional",
            "capability_keys": [sid],
            "nodes": [{"type": "RelationCue", "attrs": {"name": sid}}],
            "rules": [{"name": "resume_" + sid,
                       "match": [["x", "test_trigger", "y"]],
                       "effects": [["add_edge", "x", "test_receipt", "y"]]}],
        }
        (tmp_path / (name + ".json")).write_text(json.dumps(manifest))
    reads = Counter()
    read = Path.read_bytes

    def counted(path):
        if tmp_path in path.parents and path.is_file():
            reads[path.stem] += 1
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", counted)
    with closing(WorldAdapter(seeds=())) as world:
        daemon._reconcile_checkpoint_seeds(world, {"selected", "learnt", "optional"})
        assert reads == {"selected": 1, "outside": 1, "learnt": 1, "optional": 1}
        assert world.inner.rule_names() == ["resume_selected", "resume_learnt"]
        assert [world.s.node(n)["attrs"]["name"] for n in world.s.nodes("RelationCue")] == ["selected"]
        assert [world.s.node(n)["attrs"]["name"] for n in world.s.nodes("CapKey")] == ["selected"]
        daemon._reconcile_checkpoint_seeds(world, None)
        assert set(world.inner.rule_names()) == {"resume_selected", "resume_learnt", "resume_outside"}
        assert not agent_installs(world.s, world.agent)
