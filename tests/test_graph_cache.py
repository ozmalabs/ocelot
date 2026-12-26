"""Live worlds, native revisions and host bookkeeping must stay isolated."""

import gc
import weakref
from types import SimpleNamespace

import substrate_rs as srs

from domains import analogical_thinking, analogy_search, collapse_watch
from domains import concept_graph, reflective_faculty, rule_signature
from domains.graph_cache import GraphCache, graph_revision


def test_entries_expire_and_only_match_the_owning_world_at_one_revision():
    cache = GraphCache()
    sub = srs.Substrate()
    peer = srs.Substrate()
    version = graph_revision(sub)
    assert version == graph_revision(peer)
    assert cache.put(sub, version, "first")
    assert cache.get(peer, version) is None
    assert cache.get(sub, version) == "first"
    sub.add_node("Concept", {})
    assert cache.get(sub, graph_revision(sub)) is None
    assert cache.put(sub, graph_revision(sub), "second")
    assert cache.get(sub, version) is None
    assert len(cache._entries) == 1
    owner = weakref.ref(sub)
    del sub
    gc.collect()
    assert owner() is None and len(cache._entries) == 0


def test_opaque_or_unversioned_adapters_do_not_share_data():
    cache = GraphCache()
    for owner in (object(), SimpleNamespace()):
        assert not cache.put(owner, 0, "old")
        assert cache.get(owner, 0) is None
    sub = srs.Substrate()
    assert not cache.put(sub, None, "old")
    assert cache.get(sub, None) is None

    class EqualByValue:
        def __hash__(self):
            return 1

        def __eq__(self, other):
            return isinstance(other, EqualByValue)

    first, second = EqualByValue(), EqualByValue()
    cache.put(first, 0, "old")
    assert cache.get(second, 0) is None


def test_each_short_lived_world_installs_and_rereads_its_own_signature_program():
    for _ in range(9):
        sub = srs.Substrate()
        first = rule_signature.signature_program(sub)
        root, = sub.nodes("SignatureProgram")
        assert rule_signature.signature_program(sub) == first
        sub.set_attr(root, "oracles_text", "held")
        assert rule_signature.signature_program(sub)[1] == ["held"]
        assert len(sub.nodes("SignatureProgram")) == 1
        del sub


def test_equal_size_edits_refresh_codebook_and_cue_index():
    sub = srs.Substrate()
    role = sub.add_node("DimensionEdgeRole", {"dimension": "time", "edge_type": "delay"})
    cue = sub.add_node("RelationCue", {"name": "sequence", "relation": '["earlier"]'})
    assert analogy_search._qualia_schema(sub)["edge_role"] == {"delay": "time"}
    assert reflective_faculty._relation_cue_index(sub) == {("earlier",): "sequence"}
    sub.set_attr(role, "dimension", "duration")
    sub.set_attr(cue, "relation", '["later"]')
    assert analogy_search._qualia_schema(sub)["edge_role"] == {"delay": "duration"}
    assert reflective_faculty._relation_cue_index(sub) == {("later",): "sequence"}


def test_readings_follow_concept_edits_and_vocabulary_renames_at_constant_counts():
    sub = srs.Substrate()
    topic = sub.add_node("Concept", {"name": "traffic", "definition": "buffer input"})
    principle = sub.add_node("ShapePrinciple", {"name": "hold", "keywords": ["buffer"]})
    shape = sub.add_node("MetaShape", {"name": "storage"})
    sub._inner.add_edge_unchecked(shape, "has_principle", principle, {})
    read = analogical_thinking._concept_reading
    axes = analogical_thinking._vocabulary_keys
    counts = analogical_thinking.metashape_realisation_counts
    assert read(sub, topic)["shape"] == {"storage": frozenset({"definition"})}
    assert counts(sub) == {"storage": 1}
    assert ("shape", "storage") in axes(sub)
    sub.set_attr(topic, "definition", "transmit input")
    assert read(sub, topic)["shape"] == {}
    assert counts(sub) == {}
    sub.set_attr(shape, "name", "transfer")
    sub.set_attr(principle, "keywords", ["transmit"])
    assert ("shape", "transfer") in axes(sub)
    assert ("shape", "storage") not in axes(sub)
    assert counts(sub) == {"transfer": 1}


def test_concept_model_tracks_edges_and_renames_with_one_microtheory():
    sub = srs.Substrate()
    agent = SimpleNamespace(s=sub)
    theory = sub.add_node("Microtheory", {"name": "topic"})
    concept = sub.add_node("Concept", {"name": "first"})
    assert concept_graph._model(agent)["df"] == {"topic": 1}
    sub._inner.add_edge_unchecked(theory, "has_concept", concept, {})
    assert concept_graph._model(agent)["df"] == {"topic": 1, "first": 1}
    sub.set_attr(concept, "name", "second")
    assert concept_graph._model(agent)["df"] == {"topic": 1, "second": 1}


def test_integrity_observes_same_length_rule_changes_and_rechecks_new_summaries():
    class Rules:
        epoch = 0
        exports = 0

        def experiment_graph_rule_revision(self):
            return (0, self.epoch, 1)

        def export_rules(self):
            self.exports += 1
            return [{"name": "sensitive", "match": "Loop", "active": bool(self.epoch)}]

    native = Rules()
    sub = srs.Substrate()
    sub.add_node("ImprovementIntegrity", {"protected_node_types": ["Loop"]})
    ensure = reflective_faculty._ensure_improvement_integrity
    assert ensure(sub, native) == set()
    native.epoch = 1
    assert ensure(sub, native) == {"sensitive"}
    summary = sub.add_node("RuleSummary", {"name": "sensitive", "skippable": 1.0})
    assert ensure(sub, native) == {"sensitive"}
    assert sub.node(summary)["attrs"]["skippable"] == 0.0
    assert native.exports == 2


def test_collapse_cadence_is_local_to_each_live_agent(monkeypatch):
    monkeypatch.setattr(collapse_watch, "predict_collapse", lambda agent: agent)
    a, b = srs.Substrate(), srs.Substrate()
    scan = collapse_watch.scan_and_predict
    assert scan(a, every_n=2) is None
    assert scan(b, every_n=2) is None
    a.add_node("Concept", {})
    assert scan(a, every_n=2) is a
    assert scan(b, every_n=2) is b
