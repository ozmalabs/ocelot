"""Conformance between native installs, profile selections and saved graphs."""
from collections import Counter
import json

import pytest

from domains import seed_registry as _registrations  # noqa: F401
from substrate import seed_loader
from substrate.boot_all import load_all_seeds
from substrate.boot_core import (
    CORE_SEEDS, installed_seeds, load_seeds_into, register_seed_concepts,
)
from substrate.seed_installation import agent_installs
from substrate.seeds import REGISTRY
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def empty():
    world = WorldAdapter(seeds=())
    yield world
    world.close()


def write_seed(root, sid, **fields):
    (root / f"{sid}.json").write_text(json.dumps({"id": sid, **fields}))


def rules(world):
    return Counter(r["name"] for r in world.inner.export_rules())


def test_every_registered_manifest_has_current_version_and_reachable_dependencies():
    for sid in REGISTRY.known():
        registration = REGISTRY.get(sid)
        closure = [item.id for item in REGISTRY.resolve([sid])]
        assert closure[-1] == sid and len(closure) == len(set(closure))
        if sid == "curiosity_agent":
            assert registration.installer is None
            continue
        data = seed_loader.raw_manifest_for(sid)
        assert registration.version == data["version"], sid
        assert set(registration.depends_on) == set(data.get("depends_on", ())) - {"core"}, sid


def test_cold_boot_and_restore_reuse_core_and_dependency_records(tmp_path):
    world = WorldAdapter()
    path = tmp_path / "world.json"
    try:
        installed = installed_seeds(world.s)
        assert set(installed) == set(CORE_SEEDS)
        assert "dual_process_core" not in installed
        assert world.s.node(installed["memory_core"])["attrs"]["version"] == "1.2.0"
        before = (world.s.node_count(), world.s.edge_count(), rules(world))
        assert load_seeds_into(world.s, world.agent, CORE_SEEDS) == installed
        assert (world.s.node_count(), world.s.edge_count(), rules(world)) == before
        world.save(path)
    finally:
        world.close()
    restored = WorldAdapter.load(path)
    try:
        state = (restored.s.node_count(), restored.s.edge_count(), rules(restored))
        assert load_seeds_into(restored.s, restored.agent, ["decision_core"]) == installed
        assert (restored.s.node_count(), restored.s.edge_count(), rules(restored)) == state
        assert state[2]["create_goal_from_request"] == 1
    finally:
        restored.close()


def test_registry_bundle_and_builtin_dependency_resolve_once(empty):
    result = load_seeds_into(empty.s, empty.agent, ["curiosity_agent", "core"])
    assert "core" not in result
    assert set(REGISTRY.get("curiosity_agent").depends_on) <= set(result)
    assert len(empty.inner.neighbours(result["curiosity_agent"], "depends_on")) == len(
        REGISTRY.get("curiosity_agent").depends_on)
    assert load_seeds_into(empty.s, empty.agent, ["curiosity_agent"]) == result


def test_bare_summary_cannot_replace_a_frozen_native_install(empty):
    empty.s.add_node("SeedSummary", {"seed_id": "decision_core", "skippable": 1.0})
    assert installed_seeds(empty.s) == {}
    first = load_all_seeds(empty, seed_ids=["decision_core"], skip=["decision_core"])
    assert first["refused_skips"] == ["decision_core"]
    assert first["reused_seed_ids"] == []
    assert first["failed"] == []
    assert rules(empty)["create_goal_from_request"] == 1
    receipt, = empty.s.nodes("SeedSummary")
    assert empty.s.node(receipt)["attrs"]["skippable"] == 0
    assert agent_installs(empty.s, empty.agent)["decision_core"] == receipt
    second = load_all_seeds(empty, seed_ids=["decision_core"])
    assert second["reused_seed_ids"] == ["decision_core"]
    load_seeds_into(empty.s, empty.agent, ["decision_core"])
    assert rules(empty)["create_goal_from_request"] == 1


def test_native_then_bulk_retains_local_identity_and_refuses_changed_source(empty, tmp_path, monkeypatch):
    monkeypatch.setattr(seed_loader, "SEED_DIR", tmp_path)
    node = {"local_id": 1, "type": "Item", "attrs": {"name": "first"}}
    write_seed(tmp_path, "m", depends_on=["core"], version="1", nodes=[node])
    load_seeds_into(empty.s, empty.agent, ["m"])
    original, = empty.s.nodes("Item")
    for _ in range(2):
        result = load_all_seeds(empty, tmp_path, seed_ids=["m"], track_content_node_provenance=True)
        assert result["failed"] == []
        assert result["reused_seed_ids"] == ["m"]
        assert result["content_node_provenance"][original.value]["name"] == "first"
        assert empty.s.nodes("Item") == [original]
    node["attrs"]["name"] = "changed-without-version-bump"
    write_seed(tmp_path, "m", depends_on=["core"], version="1", nodes=[node])
    with pytest.raises(ValueError, match="seed conflict"):
        load_seeds_into(empty.s, empty.agent, ["m"])
    result = load_all_seeds(empty, tmp_path)
    assert result["loaded"] == 0 and "seed conflict" in result["failed"][0]
    assert empty.s.nodes("Item") == [original]


@pytest.mark.parametrize("field,item", [
    ("rules", {"name": "broken", "match": "invalid"}),
    ("productions", {"subject_type": "A", "edge_type": "x", "object_type": "B"}),
    ("reflexes", {"name": "has-no-stimulus"}),
])
def test_partial_native_install_is_an_anomaly_not_an_installed_seed(
        empty, tmp_path, monkeypatch, field, item):
    monkeypatch.setattr(seed_loader, "SEED_DIR", tmp_path)
    write_seed(tmp_path, "incomplete", **{field: [item]})
    result = load_all_seeds(empty, tmp_path)
    assert result["loaded"] == 0
    assert f"{field} accepted 0/1" in result["failed"][0]
    assert not installed_seeds(empty.s) and not empty.s.nodes("SeedSummary")
    anomaly, = empty.s.nodes("BootSeedAnomaly")
    assert empty.s.node(anomaly)["attrs"]["seed_id"] == "incomplete"
    with pytest.raises(ValueError, match=field):
        load_seeds_into(empty.s, empty.agent, ["incomplete"])


def test_invalid_file_is_visible_and_selected_rejection_precedes_mutation(empty, tmp_path):
    (tmp_path / "broken.json").write_text("{")
    write_seed(tmp_path, "good", depends_on=["core"])
    before = (empty.s.node_count(), empty.s.edge_count())
    selected = load_all_seeds(empty, tmp_path, seed_ids=["broken", "good"])
    assert selected["status"] == "selection_incomplete"
    assert selected["selection"]["unresolved"]["invalid_manifests"][0][0] == "broken"
    assert (empty.s.node_count(), empty.s.edge_count()) == before
    report = load_all_seeds(empty, tmp_path)
    assert report["loaded_seed_ids"] == ["good"]
    assert report["failed"][0].startswith("broken:JSONDecodeError")


def test_empty_content_selection_can_be_expanded_to_a_full_install(empty, tmp_path):
    write_seed(tmp_path, "words", selective_content_keys=True, nodes=[
        {"local_id": 0, "type": "Microtheory", "attrs": {"name": "vocabulary"}},
        {"local_id": 1, "type": "Concept", "attrs": {"name": "a"}},
        {"local_id": 2, "type": "Concept",
         "attrs": {"name": "route", "instruction_route": "request"}},
    ], edges=[{"src": {"local": 0}, "type": "has_concept", "tgt": {"local": i}}
              for i in (1, 2)])
    initial = load_all_seeds(empty, tmp_path, seed_ids=["words"], content_keys=())
    assert initial["failed"] == []
    route, = empty.s.nodes("Concept")
    assert empty.s.node(route)["attrs"]["name"] == "route"
    assert "words" not in installed_seeds(empty.s)
    scaffold, = empty.s.nodes("Microtheory")
    assert list(empty.inner.neighbours(scaffold, "has_concept")) == [route]
    for _ in range(2):
        complete = load_all_seeds(empty, tmp_path, seed_ids=["words"])
        assert complete["failed"] == []
        assert "words" in installed_seeds(empty.s)
        assert list(empty.s.nodes("Microtheory")) == [scaffold]
        words = list(empty.s.nodes("Concept"))
        assert route in words and len(words) == 2
        assert set(empty.inner.neighbours(scaffold, "has_concept")) == set(words)


def test_selective_loading_preserves_scaffold_and_cannot_mask_a_changed_entry(empty, tmp_path):
    nodes = [
        {"local_id": 0, "type": "Microtheory", "attrs": {"name": "vocabulary"}},
        {"local_id": 1, "type": "Concept", "attrs": {"name": "a"}},
        {"local_id": 2, "type": "Concept", "attrs": {"name": "b"}},
    ]
    edges = [{"src": {"local": 0}, "type": "has_concept", "tgt": {"local": i}}
             for i in (1, 2)]
    write_seed(tmp_path, "words", selective_content_keys=True, nodes=nodes, edges=edges)
    for name in ("a", "b", "a"):
        result = load_all_seeds(empty, tmp_path, content_keys=[name])
        assert result["failed"] == []
        assert "words" not in installed_seeds(empty.s)
    scaffold, = empty.s.nodes("Microtheory")
    assert len(empty.s.nodes("Concept")) == 2
    assert set(empty.inner.neighbours(scaffold, "has_concept")) == set(empty.s.nodes("Concept"))
    nodes[1]["attrs"]["name"] = "different"
    write_seed(tmp_path, "words", selective_content_keys=True, nodes=nodes, edges=edges)
    report = load_all_seeds(empty, tmp_path, content_keys=["different"])
    assert "seed conflict" in report["failed"][0]


def test_grounded_concept_uses_the_original_term_and_holds(empty, tmp_path, monkeypatch):
    monkeypatch.setattr(seed_loader, "SEED_DIR", tmp_path)
    write_seed(tmp_path, "definitions", concepts=[
        {"name": "truth", "definition": {"type": "Lit", "value": True}},
        {"name": "description", "definition": "prose only"},
    ])
    assert register_seed_concepts(empty, "definitions") == ["truth"]
    assert empty.inner.evaluate(
        {"type": "Holds", "concept": "truth", "node": {"type": "Var", "name": "x"}},
        {"x": empty.agent}) is True


@pytest.mark.parametrize("target", ["chosen_action", "classification"])
def test_shared_names_keep_their_own_provider_after_incremental_boot(empty, tmp_path, target):
    from domains import reflective_faculty as rf
    from domains import self_model
    rule = {"name": "shared", "match": [["a", "contains", "b"]],
            "where": {"type": "Lit", "value": True},
            "effects": [["set_attr", "a", target, "first"]]}
    write_seed(tmp_path, "z", rules=[rule])
    write_seed(tmp_path, "a", rules=[dict(rule, effects=[
        ["set_attr", "a", target, "second"]])])
    first = load_all_seeds(empty, tmp_path, seed_ids=["z"])
    assert first["failed"] == []
    (_, attrs), = self_model._find_rule_summaries(empty.s, "shared")
    assert attrs["from_seed"] == "z"  # first alphabetically would be "a"
    assert rf._rule_seed_map(empty.s)["shared"] == "z"
    ensure = (rf._ensure_acting_rule_provenance if target == "chosen_action"
              else rf._ensure_general_rule_provenance)
    ensure(empty.s, empty.inner)
    assert self_model._find_rule_summaries(empty.s, "shared")[0][1]["skippable"] == 1
    second = load_all_seeds(empty, tmp_path, seed_ids=["a"])
    assert second["failed"] == []
    ensure(empty.s, empty.inner)
    assert "shared" not in rf._rule_seed_map(empty.s)
    attrs = [a for _, a in self_model._find_rule_summaries(empty.s, "shared")]
    assert sorted((a["rule_slot"], a["from_seed"]) for a in attrs) == [(0, "z"), (1, "a")]
    assert all(a["ambiguous_name"] and not a["skippable"] for a in attrs)
    denied, reason = rf._rule_denylisted(empty.s, "shared")
    assert denied and "ambiguous" in reason


def test_adoption_rechecks_the_protected_closure_on_a_stale_graph(empty):
    from domains import reflective_faculty as rf
    empty.s.add_node("RuleSummary", {"name": "example", "from_seed": "program_synthesis"})
    empty.s.add_node("SeedSummary", {"seed_id": "program_synthesis", "skippable": 1.0})
    denied, reason = rf._rule_denylisted(empty.s, "example")
    assert denied and "non-skippable" in reason


def test_adoption_requires_the_current_executable_body_even_with_a_unique_name(empty):
    from domains import reflective_faculty as rf

    rule = {"name": "unique", "match": [["a", "contains", "b"]],
            "where": {"type": "Lit", "value": True},
            "effects": [["set_attr", "a", "selected", 1]]}
    empty.inner.add_rule(rule)
    node = empty.s.add_node("RuleSummary", {"name": "unique", "from_seed": "example",
                                           "rule_json": json.dumps(rule)})
    empty.s.add_node("SeedSummary", {"seed_id": "example", "skippable": 1.0})
    assert rf._rule_denylisted(empty.s, "unique") == (False, "")
    empty.s.set_attr(node, "rule_json", json.dumps(dict(rule, where={"type": "Lit", "value": False})))
    denied, reason = rf._rule_denylisted(empty.s, "unique")
    assert denied and "body changed" in reason
    empty.s.set_attr(node, "rule_json", "{")
    assert rf._rule_denylisted(empty.s, "unique")[0] is True


@pytest.mark.parametrize("family", ["acting", "general", "reply", "where_literal"])
@pytest.mark.parametrize("change", ["duplicate", "retire"])
def test_lazy_rule_mirrors_withdraw_stale_targets_before_the_next_full_refresh(empty, family, change):
    from domains import reflective_faculty as rf
    from domains import self_model

    effects = [["add_node", "msg", "Message", {"from": "agent"}]]
    if family == "acting":
        effects.append(["set_attr", "a", "chosen_action", "respond"])
    rule = {"name": "shared", "match": [["a", "contains", "b"]],
            "where": {"type": "Gt", "a": {"type": "Lit", "value": 3},
                      "b": {"type": "Lit", "value": 1}},
            "effects": effects}
    empty.inner.add_rule(rule)
    ensure = getattr(rf, f"_ensure_{family}_rule_provenance")
    ensure(empty.s, empty.inner)
    (node, attrs), = self_model._find_rule_summaries(empty.s, "shared")
    assert attrs["skippable"] == 1
    empty.s.set_attr(node, "from_seed", "example")
    empty.s.add_node("SeedSummary", {"seed_id": "example", "skippable": 1.0})
    assert rf._rule_denylisted(empty.s, "shared")[0] is False
    if change == "duplicate":
        empty.inner.add_rule(rule)
    else:
        assert empty.inner.replace_active_rule_by_name("shared", None)
    # A direct store edit can precede both selection and the full self-model mirror.
    assert rf._rule_denylisted(empty.s, "shared")[0] is True
    ensure(empty.s, empty.inner)
    (same, attrs), = self_model._find_rule_summaries(empty.s, "shared")
    assert same == node and attrs["skippable"] == 0
    if change == "duplicate":
        assert attrs["ambiguous_name"] == 1
    else:
        assert attrs["active"] == 0
    assert rf._pick_reply_rule(empty, ["shared"])["picked"] is None


def test_rule_lookups_match_exact_active_bodies_and_keep_slots_on_restart(empty, tmp_path):
    from substrate.seed_installation import active_rule_slots, rule_names

    for name in ("similar", "same", "same_variant", "same", "same"):
        empty.inner.add_rule({
            "name": name, "match": [["a", "contains", "b"]],
            "where": {"type": "Lit", "value": True},
            "effects": [["set_attr", "a", "out", name]]})
    assert empty.inner.remove_rule(1)
    path = tmp_path / "rules.json"
    empty.save(str(path))
    restored = WorldAdapter.load(str(path))
    try:
        for agent in (empty, restored):
            native = agent.inner
            before = native.export_rules()
            assert rule_names(native) == [r["name"] for r in before]
            assert active_rule_slots(native, ["missing"]) == []
            assert active_rule_slots(native, ["same", "same"]) == [
                [slot, before[slot]] for slot in (3, 4)]
            assert native.export_rules() == before
    finally:
        restored.close()


def test_repeated_language_install_probes_do_not_export_the_store(empty, monkeypatch):
    from domains import actor_goals, meaning_inference, media_analysis

    def forbidden():
        pytest.fail("a name lookup exported the entire rule store")

    monkeypatch.setattr(empty.inner, "export_rules", forbidden)
    for _ in range(2):
        media_analysis.ensure_media_analysis_seed(empty)
        meaning_inference.ensure_meaning_inference_seed(empty)
        actor_goals.ensure_actor_goals_seed(empty)
    names = Counter(empty.inner.rule_names())
    assert names["mint_actor_goal"] == names["infer_sense_mint"] == 1
    assert names["mint_agent_deletion"] == 1


def test_retry_keeps_successful_dependency_when_parent_is_invalid(empty, tmp_path, monkeypatch):
    monkeypatch.setattr(seed_loader, "SEED_DIR", tmp_path)
    write_seed(tmp_path, "base", nodes=[{"type": "Item", "local_id": 1}])
    write_seed(tmp_path, "child", depends_on=["base"],
               rules=[{"name": "invalid", "match": "bad"}])
    with pytest.raises(ValueError, match="rules accepted 0/1"):
        load_seeds_into(empty.s, empty.agent, ["child"])
    first = agent_installs(empty.s, empty.agent)
    assert set(first) == {"base"}
    item, = empty.s.nodes("Item")
    write_seed(tmp_path, "child", depends_on=["base"])
    after = load_seeds_into(empty.s, empty.agent, ["child"])
    assert empty.s.nodes("Item") == [item]
    assert after["base"] == first["base"]
    assert empty.inner.has_edge(after["child"], "depends_on", first["base"])


def test_existing_conflict_precedes_installing_an_independent_provider(empty, tmp_path, monkeypatch):
    monkeypatch.setattr(seed_loader, "SEED_DIR", tmp_path)
    write_seed(tmp_path, "old", version="1")
    write_seed(tmp_path, "new", nodes=[{"type": "Item", "local_id": 1}])
    load_seeds_into(empty.s, empty.agent, ["old"])
    before = (empty.s.node_count(), empty.s.edge_count(), empty.inner.rule_count())
    write_seed(tmp_path, "old", version="2")
    with pytest.raises(ValueError, match="seed conflict"):
        load_seeds_into(empty.s, empty.agent, ["new", "old"])
    assert (empty.s.node_count(), empty.s.edge_count(), empty.inner.rule_count()) == before


@pytest.mark.parametrize("cortex_first", [True, False])
def test_code_authoring_vocabulary_shared_by_cortex_and_full_boot(empty, tmp_path, cortex_first):
    from domains.code_authoring import install_code_authoring_mt

    for name in ("code_authoring", "neural_networks"):
        data = seed_loader.raw_manifest_for(name)
        (tmp_path / f"{name}.json").write_text(json.dumps(data))
    for name in ("compiler_theory", "machine_learning", "design_patterns"):
        write_seed(tmp_path, name, microtheory={"name": name})
    # Short names also occur outside the theory hierarchy.
    empty.s.add_node("Concept", {"name": "compiler_theory"})
    empty.s.add_node("Concept", {"name": "code_authoring"})
    if cortex_first:
        install_code_authoring_mt(empty.s)
    report = load_all_seeds(empty, tmp_path)
    assert not report["failed"]
    assert not report["unresolved_dependencies"]
    assert not report["unresolved_content_references"]
    assert report.get("relations_unresolved", 0) == 0

    def theory(name):
        node, = (n for n in empty.s.nodes("Microtheory")
                 if empty.s.node(n)["attrs"].get("name") == name)
        return node

    mt = theory("code_authoring")
    assert empty.s.has_edge(mt, "genlMt", theory("compiler_theory"))
    assert empty.s.has_edge(theory("neural_networks"), "genlMt", mt)
    before = (empty.s.node_count(), empty.s.edge_count())
    assert install_code_authoring_mt(empty.s) == mt
    assert install_code_authoring_mt(empty.s) == mt
    names = Counter(empty.s.node(n)["attrs"]["name"] for n in empty.s.neighbours(mt, "has_concept"))
    assert names == Counter(["hot_path", "replacement_target", "code_draft",
                             "validation_result", "code_installation"])
    assert (empty.s.node_count(), empty.s.edge_count()) == before


def test_invention_configuration_is_consumed_by_its_own_installers(empty, tmp_path):
    from domains.discriminative_invention import _disc_root
    from domains.invention_management import install_invention_management

    rows = [("discriminative_invention", "discriminative_root", _disc_root),
            ("invention_management", "development_root",
             lambda s: install_invention_management(s)["root"])]
    for name, key, installer in rows:
        data = seed_loader.raw_manifest_for(name)
        (tmp_path / f"{name}.json").write_text(json.dumps(data))
        node = installer(empty.s)
        actual = empty.s.node(node)["attrs"]
        assert all(actual[k] == value for k, value in data[key].items())
    report = load_all_seeds(empty, tmp_path)
    assert report["loaded"] == 0 and not report["failed"]
    assert not report["unresolved_dependencies"]
    assert not agent_installs(empty.s, empty.agent)


@pytest.mark.parametrize("profile_first", [True, False])
def test_coding_readers_reuse_the_same_installs_in_both_orders_and_after_restore(
        empty, tmp_path, profile_first):
    from domains import code_reading, code_writing, code_write_growth
    from domains import prog_ir_signature, prog_chunk_growth, prog_synthesis
    from substrate.seed_installation import rule_slot_owners

    requested = {
        "code_constructions", "code_write_constructions", "write_shape_predication",
        "code_write_gap", "program_synthesis", "program_synthesis_grounding",
        "code_write_request_cues", "exact_families", "program_synthesis_opgrammar",
        "mbpp_exemplars", "prog_construction_loop", "prog_chunk_growth", "mbpp_train_diet",
    }
    manifests = {}
    todo = list(requested)
    while todo:
        sid = todo.pop()
        if sid == "core" or sid in manifests:
            continue
        data = seed_loader.raw_manifest_for(sid)
        manifests[sid] = data
        (tmp_path / f"{sid}.json").write_text(json.dumps(data))
        todo.extend(data.get("depends_on", ()))

    def use(world):
        code_reading.ensure_codebook(world)
        code_writing.ensure_write_codebook(world)
        code_write_growth.ensure_growth_rules(world)
        prog_synthesis.ensure_program_synthesis(world.s, world.inner, world.agent, load_bigrams=False)
        prog_ir_signature.ensure_prog_construction_loop(world.s, world.inner, world.agent)
        prog_chunk_growth.ensure_chunk_growth(world.s, world.inner, world.agent)
        return prog_chunk_growth.ensure_mbpp_train_diet(world.s, world.inner, world.agent)

    if not profile_first:
        assert use(empty) == len(manifests["mbpp_train_diet"]["nodes"])
    native = agent_installs(empty.s, empty.agent)
    report = load_all_seeds(empty, tmp_path, seed_ids=sorted(requested))
    assert not report["failed"]
    assert set(report["reused_seed_ids"]) == set(native)
    assert use(empty) == 0
    records = agent_installs(empty.s, empty.agent)
    assert set(records) == set(manifests)
    assert set(records.values()) == set(empty.s.neighbours(empty.agent, "has_seed_install"))
    assert all(records[sid] == n for sid, n in native.items())
    for sid, node in records.items():
        assert empty.s.node(node)["type"] == "SeedSummary"
        for dep in manifests[sid].get("depends_on", ()):
            if dep != "core":
                assert empty.s.has_edge(node, "depends_on", records[dep])
    names = empty.inner.rule_names()
    assert len(names) == len(set(names))
    assert len(rule_slot_owners(empty.s, names)) == len(names)
    assert len(empty.s.nodes("SynthOp")) == len(manifests["program_synthesis_opgrammar"]["nodes"])
    assert len(empty.s.nodes("Exemplar")) == len(manifests["mbpp_exemplars"]["nodes"])
    for example in empty.s.nodes("Exemplar"):
        assert len(empty.s.neighbours(example, "ir_subgraph")) == 1

    path = tmp_path / "checkpoint"
    empty.save(path)
    restored = WorldAdapter.load(path)
    try:
        sizes = restored.s.node_count(), restored.s.edge_count()
        assert use(restored) == 0
        assert agent_installs(restored.s, restored.agent) == records
        assert restored.inner.rule_names() == names
        assert (restored.s.node_count(), restored.s.edge_count()) == sizes
    finally:
        restored.close()


def test_on_demand_lookup_is_agent_scoped_and_ignores_catalogue_entries(empty):
    from substrate.boot_core import ensure_native_seeds

    sid = "code_constructions"
    empty.s.add_node("SeedSummary", {"seed_id": sid})
    other = empty.s.add_node("Agent", {})
    for agent in (empty.agent, other):
        assert ensure_native_seeds(empty.s, agent, [sid])[sid] > 0
        assert ensure_native_seeds(empty.s, agent, [sid]) == {}
    assert agent_installs(empty.s, empty.agent)[sid] != agent_installs(empty.s, other)[sid]


@pytest.mark.parametrize("catalogue_first", [True, False])
def test_daemon_capability_catalogue_and_native_install_share_one_provider(empty, catalogue_first):
    from scripts.jabberwock_daemon import _reconcile_seed_capkeys
    from substrate.boot_core import ensure_native_seeds

    sid = "comprehend_instruction"
    if catalogue_first:
        assert _reconcile_seed_capkeys(empty, seed_ids={sid}) > 0
        assert sid not in agent_installs(empty.s, empty.agent)
    ensure_native_seeds(empty.s, empty.agent, [sid])
    receipt = agent_installs(empty.s, empty.agent)[sid]
    added = _reconcile_seed_capkeys(empty, seed_ids={sid})
    assert (added == 0) == catalogue_first
    keys = empty.s.neighbours(receipt, "provides_key")
    assert keys
    assert _reconcile_seed_capkeys(empty, seed_ids={sid}) == 0
    report = load_all_seeds(empty, seed_ids=[sid])
    assert not report["failed"] and sid in report["reused_seed_ids"]
    assert [node for node in empty.s.nodes("SeedSummary")
            if empty.s.node(node)["attrs"].get("seed_id") == sid] == [receipt]
    assert agent_installs(empty.s, empty.agent)[sid] == receipt
    assert empty.s.neighbours(receipt, "provides_key") == keys


def test_late_conversation_profile_reuses_minimal_language_and_reading_providers(empty):
    from domains.reflective_faculty import _ensure_shape_decode_loop
    from substrate.boot_profiles import load_conversation_seed_profile
    from substrate.seed_installation import rule_slot_owners

    empty._ensure_comprehension_seeds()
    _ensure_shape_decode_loop(empty.s, empty.inner, empty.agent)
    before = agent_installs(empty.s, empty.agent)
    assert "jabberwock_creator" not in before
    assert {"speech_act_classify", "communication_intent_arbitration", "self_processes",
            "movement_affordances", "inference_affordances", "shape_decode_loop"} <= before.keys()
    accounts = {empty.s.node(n)["attrs"]["name"]: empty.s.node(n)["attrs"]["account"]
                for n in empty.s.neighbours(empty.agent, "holds_capability")}
    assert {"embodied_dance", "spatial_inference", "spatial_navigation"} <= accounts.keys()
    assert "can't dance" in accounts["embodied_dance"]
    assert "modeled" in accounts["spatial_navigation"]
    report = load_conversation_seed_profile(empty, content_keys=("hello",))
    assert not report["failed"]
    assert before.keys() <= set(report["reused_seed_ids"])
    records = agent_installs(empty.s, empty.agent)
    assert all(records[sid] == node for sid, node in before.items())
    assert len(records) == len(empty.s.neighbours(empty.agent, "has_seed_install"))
    names = empty.inner.rule_names()
    assert len(names) == len(set(names)) == len(rule_slot_owners(empty.s, names))
    assert len(empty.s.nodes("HeldCapability")) == len(accounts)


@pytest.mark.parametrize("profile_first", [True, False])
def test_opt_in_faculties_and_profiles_share_rules_and_derived_codebooks(
        empty, tmp_path, monkeypatch, profile_first):
    from domains import analogy_search, cognitive_disambiguation, reading_collapse
    from domains import regulated_train_of_thought, research_agenda, substrate_extension
    from domains.comprehend_text import _detect_reflexive_rule
    from substrate.seed_installation import rule_slot_owners

    # Keep the installation test independent of the optional WordNet corpus.
    monkeypatch.setattr(cognitive_disambiguation, "_descends", lambda *_: True)
    providers = ["thinking_budget", "composer_faculty_pipeline", "research_agenda_dispatch",
                 *analogy_search.ANALOGY_SEEDS, "role_decode_loop", "event_role_frames",
                 "metonymy_patterns"]
    controller = "thought_manifold"
    rule = seed_loader.raw_manifest_for(controller)["rules"][0]["name"]

    def profile():
        report = load_all_seeds(empty, seed_ids=providers)
        assert not report["failed"]
        assert controller not in report["loaded_seed_ids"]

    def use(world):
        regulated_train_of_thought._native_controller_graph(world)
        research_agenda._ensure_dispatch_seed(world)
        substrate_extension._ensure_pipeline_vocab(world)
        analogy_search._ensure_seed(world)
        reading_collapse.ensure_event_frames(world)
        cognitive_disambiguation.ensure_metonymy_codebook(world)

    def check(world):
        records = agent_installs(world.s, world.agent)
        assert set(providers + [controller]) <= records.keys()
        names = world.inner.rule_names()
        assert len(names) == len(set(names)) == len(rule_slot_owners(world.s, names))
        assert _detect_reflexive_rule(world, [{"surface": rule}]) == rule
        assert len(world.s.nodes("RuleSummary")) == len(names)
        d = seed_loader.raw_manifest_for("event_role_frames")
        assert len(world.s.nodes("VerbFrame")) == len(d["frames"])
        assert len(world.s.nodes("RoleFrame")) == len(d["role_emits"])
        d = seed_loader.raw_manifest_for("metonymy_patterns")
        frames = world.s.nodes("SelectionalFrame")
        assert len(frames) == sum(n["type"] == "SelectionalFrame" for n in d["nodes"])
        assert any(world.inner.neighbours(n, "satisfied_by") for n in frames)
        return records, names, world.s.node_count(), world.s.edge_count()

    if profile_first:
        profile()
        assert not empty.s.nodes("ThoughtManifoldPolicy")
        assert _detect_reflexive_rule(empty, [{"surface": rule}]) is None
    use(empty)
    if not profile_first:
        profile()
    state = check(empty)
    use(empty)
    assert check(empty) == state
    checkpoint = tmp_path / "faculties"
    empty.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    try:
        use(restored)
        assert check(restored) == state
    finally:
        restored.close()


@pytest.mark.parametrize("solver_first", [False, True])
def test_can_solver_and_identity_share_the_opt_in_engine(empty, tmp_path, solver_first):
    from domains import can_self_worth_bridge as bridge, solver_dispatch as solver
    from worlds import bigville_can_beliefs as beliefs

    def state(world):
        return (world.inner.rule_names(), world.inner.grammar_to_json(),
                world.s.node_count(), world.s.edge_count())

    if solver_first:
        assert solver.ensure_can_native_engine_loaded(empty)
        beliefs.install_productions(empty.inner)
        assert not empty.s.nodes("CanSelfWorthBridgeSeedLoaded")
    bridge.ensure_can_seed(empty.inner)
    assert not solver.ensure_can_native_engine_loaded(empty)
    expected = {"can_native_reimplementation", "can_decay_identity"}
    assert agent_installs(empty.s, empty.agent).keys() == expected
    names = empty.inner.rule_names()
    assert set(names) == {rule["name"] for sid in expected
                          for rule in seed_loader.manifest_for(sid)["rules"]}
    assert len(names) == len(set(names))
    bridge.ensure_peer_comparison_seed(empty.inner)
    initial = state(empty)
    assert sum(p.get("provenance") == "bigville_can_beliefs"
               for p in initial[1]["productions"]) == 3
    path = tmp_path / "can"
    empty.save(path)
    restored = WorldAdapter.load(path)
    try:
        assert not solver.ensure_can_native_engine_loaded(restored)
        bridge.ensure_peer_comparison_seed(restored.inner)
        beliefs.install_productions(restored.inner)
        assert state(restored) == initial
    finally:
        restored.close()


def test_can_solver_requires_more_than_an_isolated_rule_name(empty):
    from domains import solver_dispatch

    seed = seed_loader.manifest_for("can_native_reimplementation")
    rule = next(r for r in seed["rules"] if r["name"] == "can_native_hebbian_mint")
    empty.inner.add_rule(rule)
    with pytest.raises(ValueError, match="incomplete or conflicting"):
        solver_dispatch.ensure_can_native_engine_loaded(empty)
    assert empty.inner.rule_count() == 1
    assert not agent_installs(empty.s, empty.agent)


def test_library_resolves_forward_links_and_reuses_grammar_on_restore(empty, tmp_path):
    from substrate.boot_all import load_seed_library, load_one_seed

    write_seed(tmp_path, "child", parent_mt="parent",
               concepts=[{"name": "parent"}, {"name": "learner"}],
               relations=[{"src": "learner", "edge": "uses", "tgt": "tool"}])
    write_seed(tmp_path, "parent", concepts=[{"name": "tool"}])
    worlds = load_seed_library(empty.s, ["child", "parent", "child"], seed_dir=tmp_path)
    assert empty.s.neighbours(worlds["child"], "genlMt") == [worlds["parent"]]
    assert empty.s.neighbours(empty._concept_by_name("learner"), "uses") == [
        empty._concept_by_name("tool")]
    grammar = empty.inner.grammar_to_json()
    assert len(grammar["productions"]) == 4
    counts = empty.s.node_count(), empty.s.edge_count()
    path = tmp_path / "library"
    empty.save(path)
    restored = WorldAdapter.load(path)
    try:
        for sid, mt in worlds.items():
            assert load_one_seed(restored.s, sid, tmp_path) == mt
        assert (restored.s.node_count(), restored.s.edge_count()) == counts
        assert restored.inner.grammar_to_json() == grammar
    finally:
        restored.close()


def test_coding_library_installs_once_including_the_agent_bridge(empty, tmp_path):
    from domains.code_writing_cortex import CodeWritingCortex
    from substrate.seed_installation import rule_slot_owners

    def install(world):
        cortex = CodeWritingCortex(world.s, agent=world).install()
        theories = {world.s.node(n)["attrs"]["name"]: n for n in
                    world.s.neighbours(cortex.cortex_nid, "owns_microtheory")}
        for child, parent in (("neural_networks", "machine_learning"),
                              ("video_coding_theory", "compilers")):
            assert world.inner.has_edge(theories[child], "genlMt", theories[parent])
        names = world.inner.rule_names()
        assert names == ["bridge_concern_to_target"]
        assert rule_slot_owners(world.s, names) == {0: "concern_to_target_bridge"}
        grammar = world.inner.grammar_to_json()
        rules = [json.dumps(p, sort_keys=True) for p in grammar["productions"]]
        assert len(rules) == len(set(rules))
        return world.s.node_count(), world.s.edge_count(), names, grammar

    initial = install(empty)
    assert install(empty) == initial
    path = tmp_path / "cortex"
    empty.save(path)
    restored = WorldAdapter.load(path)
    try:
        assert install(restored) == initial
    finally:
        restored.close()


def test_coding_library_rejects_an_unrelated_rule_with_the_bridge_name(empty):
    from domains.code_writing_cortex import CodeWritingCortex

    empty.inner.add_rule({"name": "bridge_concern_to_target",
                          "match": [["x", "unrelated", "y"]],
                          "effects": [["add_edge", "x", "untouched", "y"]]})
    with pytest.raises(ValueError, match="incomplete or conflicting"):
        CodeWritingCortex(empty.s, agent=empty)._ensure_bridge()
    assert empty.inner.rule_count() == 1
    assert not agent_installs(empty.s, empty.agent)


@pytest.mark.parametrize("profile_first", [True, False])
def test_modulators_and_profile_share_one_working_state(empty, tmp_path, profile_first):
    from domains.trait_modulator_bridge import ensure_modulator_state

    seeds = ("drives", "modulators", "affective_state_core")
    if profile_first:
        load_seeds_into(empty.s, empty.agent, seeds)
    hub, state = ensure_modulator_state(empty)
    assert hub is not None and state is not None
    assert empty.inner.node(state)["attrs"]["resolution"] == 290.0
    before = agent_installs(empty.s, empty.agent)
    assert set(seeds) <= before.keys()
    # The two opt-in manifests can only be requested from the native loader.
    load_seeds_into(empty.s, empty.agent, seeds)
    report = load_all_seeds(empty, seed_ids=["affective_state_core"])
    assert not report["failed"] and "affective_state_core" in report["reused_seed_ids"]
    checkpoint = tmp_path / "modulators.save"
    empty.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    try:
        assert ensure_modulator_state(restored) == (hub, state)
        assert len(restored.inner.nodes("AffectiveState")) == 1
        assert len(restored.inner.nodes("ModulatorState")) == 1
        names = restored.inner.rule_names()
        assert len(names) == len(set(names))
        records = agent_installs(restored.s, restored.agent)
        assert all(before[sid] == records[sid] for sid in seeds)
    finally:
        restored.close()


def test_modulator_bridge_refuses_a_single_rule_and_reuses_a_complete_direct_install(empty):
    from domains.trait_modulator_bridge import ensure_modulator_state

    manifest = seed_loader.manifest_for("modulators")
    rule = next(r for r in manifest["rules"] if r["name"] == "mod_valence")
    empty.inner.add_rule(rule)
    assert ensure_modulator_state(empty) == (None, None)
    assert empty.inner.rule_count() == 1 and not empty.inner.nodes("ModulatorState")
    with_direct = WorldAdapter(seeds=())
    try:
        with_direct.inner.load_seed_manifest(manifest, None)
        _, state = ensure_modulator_state(with_direct)
        assert with_direct.inner.node(state)["attrs"]["resolution"] == 290.0
        assert with_direct.inner.rule_names().count("mod_valence") == 1
    finally:
        with_direct.close()


@pytest.mark.parametrize("profile_first", [True, False])
def test_on_demand_readers_keep_their_programs_and_lexicons_on_extension(
        empty, profile_first, tmp_path):
    from domains import actor_goals, gap_prioritization, meaning_inference, media_analysis
    from domains import reading_review, situation_conversation, stopping_policy

    providers = ["actor_goals", "media_analysis", "meaning_inference", "reading_review",
                 "gap_prioritization", "stopping_policy", "escalation_rungs",
                 "situation_conversation_cues"]

    def open_readers(agent):
        gap_prioritization._ensure_seed(agent)
        stopping_policy._ensure_seed(agent)
        reading_review.ensure_review_seed(agent)
        actor_goals.ensure_actor_goals_seed(agent)
        media_analysis.ensure_media_analysis_seed(agent)
        meaning_inference.ensure_meaning_inference_seed(agent)
        assert situation_conversation._cue_table(agent)

    def content(agent):
        return {kind: list(agent.s.nodes(kind)) for kind in
                ("ActionGoal", "AgentiveVerb", "SelectionalClassPair", "SituationCue")}

    if profile_first:
        load_seeds_into(empty.s, empty.agent, providers)
    open_readers(empty)
    before = agent_installs(empty.s, empty.agent)
    assert set(providers) <= before.keys()
    existing = content(empty)
    assert all(existing.values())
    report = load_all_seeds(empty, seed_ids=providers)
    assert report["selection_complete"] and not report["failed"]
    assert set(providers) <= set(report["reused_seed_ids"])
    checkpoint = tmp_path / "readers.save"
    empty.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    try:
        open_readers(restored)
        assert content(restored) == existing
        current = agent_installs(restored.s, restored.agent)
        assert all(before[key] == current[key] for key in providers)
        rules = restored.inner.rule_names()
        assert len(rules) == len(set(rules))
        programs = Counter(restored.s.node(n)["attrs"].get("name")
                           for n in restored.s.nodes("Program"))
        for name in ("gap_priority", "should_continue", "cascade_pick", "review_escalate"):
            assert programs[name] == 1
    finally:
        restored.close()
