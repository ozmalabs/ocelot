"""Offline lexical resources and turn-scoped production evidence."""
from types import SimpleNamespace

import pytest

from domains import dict_teacher, situation_conversation, wiktionary_reference as wikt
from substrate.world_adapter import (
    WorldAdapter, _CONVERSATION_ERROR_SURFACE, _checked_reply_surface,
)


def test_fallback_is_local_and_respects_an_installed_dictionary_miss(monkeypatch):
    monkeypatch.setattr(wikt.slab, "open_slab", lambda name: None)
    wordnet = SimpleNamespace(
        NOUN="n", VERB="v", ADJ="a", ADV="r",
        morphy=lambda word, pos: word, synsets=lambda word, pos: pos == "v")
    monkeypatch.setattr(dict_teacher, "_wordnet", lambda: wordnet)
    assert wikt.wiktionary_pos("observe", "en") == []
    with pytest.raises(RuntimeError, match="reader failed"):
        with wikt.english_pos_fallback_scope(missing_slab_only=True):
            assert wikt.wiktionary_pos("observe", "en") == ["verb"]
            assert wikt.wiktionary_pos("observe", "es") == []
            raise RuntimeError("reader failed")
    assert wikt.wiktionary_pos("observe", "en") == []
    monkeypatch.setattr(wikt.slab, "open_slab",
                        lambda name: SimpleNamespace(lookup_list=lambda word: []))
    with wikt.english_pos_fallback_scope(missing_slab_only=True):
        assert wikt.wiktionary_pos("observe", "en") == []


def test_event_readings_rank_local_lemmas_only_if_the_english_table_is_absent(monkeypatch):
    from domains import reading_collapse as reader

    counts = {"v": [1, 4], "n": [3]}
    wordnet = SimpleNamespace(
        NOUN="n", VERB="v", ADJ="a", ADV="r",
        morphy=lambda word, pos: word if pos in counts else None,
        lemmas=lambda word, pos: [SimpleNamespace(count=lambda n=n: n) for n in counts[pos]])
    monkeypatch.setattr(dict_teacher, "_wordnet", lambda: wordnet)
    monkeypatch.setattr(wikt.slab, "open_slab", lambda name: None)
    try:
        assert reader._primary_pos("sampletoken") == "verb"
        assert reader._fallback_reading("sampletoken", "noun")
        assert reader._primary_pos("sampletoken", "es") == ""
        monkeypatch.setattr(wikt.slab, "open_slab",
                            lambda name: SimpleNamespace(lookup_list=lambda word: []))
        assert reader._primary_pos("sampletoken") == ""
        assert not reader._fallback_reading("sampletoken", "noun")
    finally:
        reader._wordnet_readings.cache_clear()


def test_review_neighbours_use_local_evidence_only_for_a_missing_index(monkeypatch):
    from domains import reading_review, wordnet_membership

    monkeypatch.setattr(wikt.slab, "open_slab", lambda name: None)
    answers = {"friend": True, "freind": False}
    monkeypatch.setattr(wordnet_membership, "has_synset", answers.get)
    assert reading_review._real_word("friend")
    assert not reading_review._real_word("freind")
    assert not reading_review._real_word("unavailable")

    index = SimpleNamespace(lookup_list=lambda word: ["noun"] if word == "newword" else [])
    monkeypatch.setattr(wikt.slab, "open_slab", lambda name: index)
    assert reading_review._real_word("newword")
    assert not reading_review._real_word("friend")


def test_graph_controls_prewarm_and_an_unavailable_parser_is_visible(monkeypatch):
    world = WorldAdapter(seeds=())
    called = []

    def missing_parser():
        called.append("parser")
        raise ImportError("no local model")

    monkeypatch.setattr(situation_conversation, "_nlp", missing_parser)
    try:
        policy = world.s.add_node("SituationObservationPolicy", {"enabled": 0})
        warm = situation_conversation.warm_observation_resources
        assert warm(world) == {"enabled": False} and not called
        world.inner.set_attr(policy, "enabled", 1)
        assert warm(world) == {"enabled": True, "parser": False,
                               "parser_error": "ImportError", "wordnet": False}
        world.s.add_node("SituationObservationPolicy", {"enabled": 1})
        assert warm(world) == {"enabled": False}
        assert called == ["parser"]
    finally:
        world.close()


def test_social_receipt_cannot_be_applied_to_another_turn_or_an_uncommitted_plan():
    world = WorldAdapter(seeds=())
    try:
        s, inner = world.s, world.inner
        incoming = s.add_node("Concept", {"name": "thanks"})
        outgoing = s.add_node("Concept", {"name": "acknowledgment"})
        turn = s.add_node("Message", {"from": "interlocutor",
                                      "adjacency_replied_act": "acknowledgment"})
        other = s.add_node("Message", {"from": "interlocutor"})
        reply = s.add_node("Message", {"from": "agent"})
        inner.add_edge_unchecked(reply, "responds_to", turn)
        inner.add_edge_unchecked(reply, "has_speech_act", outgoing)
        inner.add_edge_unchecked(turn, "has_speech_act", incoming)
        inner.add_edge_unchecked(world.agent, "sent", reply)
        text = world.surface_for("acknowledgment")
        assert _checked_reply_surface(text) == _CONVERSATION_ERROR_SURFACE
        assert world._checked_turn_reply(turn, text) == _CONVERSATION_ERROR_SURFACE

        world._last_turn_inbound = other
        assert world._release_social_reply(turn, reply, text) == text
        assert world._last_turn_inbound == other
        assert s.node(reply)["attrs"]["text"] == text
        world._bind_turn_production_receipts(turn)
        receipt, = s.nodes("ProductionGateReceipt")
        assert world._checked_turn_reply(turn, text) == text
        assert world._checked_turn_reply(other, text) == _CONVERSATION_ERROR_SURFACE
        assert world._checked_turn_reply(turn, "noted") == _CONVERSATION_ERROR_SURFACE
        assert world._checked_turn_reply(turn, "understood") == _CONVERSATION_ERROR_SURFACE
        inner.remove_edge_unchecked(receipt, "releases", reply)
        assert world._checked_turn_reply(turn, text) == _CONVERSATION_ERROR_SURFACE
        inner.add_edge_unchecked(receipt, "releases", reply)
        inner.remove_edge_unchecked(turn, "has_speech_act", incoming)
        assert world._checked_turn_reply(turn, text) == _CONVERSATION_ERROR_SURFACE
        assert world._release_social_reply(turn, reply, text) is None
    finally:
        world.close()


@pytest.mark.parametrize("queued", [True, False])
@pytest.mark.parametrize("specified", [True, False])
def test_turn_boundaries_classify_only_when_the_caller_omits_the_act(queued, specified, monkeypatch):
    world = WorldAdapter(seeds=())
    try:
        calls = []
        monkeypatch.setattr(world, "classify_speech_act",
                            lambda text: calls.append(text) or "thanks")
        kwargs = {"speech_act": "greeting"} if specified else {}
        if queued:
            inbound = world.ingest_turn("Hello.", **kwargs)
        else:
            reply = world.converse("Hello.", **kwargs)
            inbound = world._last_turn_inbound
            receipt, = world.s.nodes("ProductionGateReceipt")
            evidence = world.s.node(receipt)["attrs"]
            assert evidence["status"] == "released"
            assert evidence["surface"] == reply != _CONVERSATION_ERROR_SURFACE
        act, = world.inner.neighbours(inbound, "has_speech_act")
        assert world.s.node(act)["attrs"]["name"] == ("greeting" if specified else "thanks")
        assert calls == ([] if specified else ["Hello."])
    finally:
        world.close()


def test_self_process_question_uses_the_held_account_before_the_construction_table():
    from domains.comprehend_text import comprehend_text
    from substrate.boot_core import load_seeds_into

    world = WorldAdapter(seeds=())
    try:
        question = "How do you perceive?"
        empty = comprehend_text(world, question)
        assert (empty.dispatch or {}).get("meta_target") != "self_process"
        load_seeds_into(world.s, world.agent, ["self_processes"])
        for prompt, key in [(question, "perceiving"), ("How do you learn?", "learning"),
                            ("How does a world attach to you?", "world_attachment")]:
            reply = comprehend_text(world, prompt)
            assert reply.dispatch["meta_target"] == "self_process"
            assert reply.dispatch["meta_arg"] == key
            assert reply.dispatch["strategy"] == "self_process_grounded"
        for other in ("How do you sleep?", "How are you organised?"):
            assert (comprehend_text(world, other).dispatch or {}).get("meta_target") != "self_process"
    finally:
        world.close()


@pytest.mark.parametrize("gloss, outcome", [
    (None, None), ("undetermined", None), ("a village and a liquid", None),
    ("a liquid compound", "substantive"), ("a hamlet in a parish", "silence"),
])
def test_understanding_requires_evidence_for_both_clean_and_defective_readings(
        gloss, outcome, monkeypatch):
    from domains.understanding_self_improvement import perceive_understanding_gaps

    calls = []
    monkeypatch.setattr(wikt, "wiktionary_pos", lambda word, lang: [])
    monkeypatch.setattr(wikt, "wiktionary_gloss",
                        lambda word, lang: calls.append((word, lang)) or gloss)
    world = WorldAdapter(seeds=())
    try:
        result = perceive_understanding_gaps(world)
        assert calls == [("water", "en")]
        report = result["report"]
        assert "nominal_extraction" in report["unavailable"]
        assert ("context_sense" in report["unavailable"]) == (outcome is None)
        expected = {} if outcome is None else {"context_sense": outcome}
        assert report["observations"] == expected
        assert report["competence"].keys() == expected.keys()
        assert len(result["gaps"]) == int(outcome == "silence")
        if result["gaps"]:
            assert result["features"][result["gaps"][0]]["sense_fits_context"] == 0.0
    finally:
        world.close()


def test_nominal_filter_verification_uses_the_same_lexicon_as_perception(monkeypatch):
    from domains import understanding_self_improvement as learner

    monkeypatch.setattr(wikt.slab, "open_slab", lambda name: None)
    world = WorldAdapter(seeds=())
    try:
        if not dict_teacher._wordnet():
            pytest.skip("offline WordNet fallback is unavailable")
        shape = "non-nominal-extraction"
        assert learner.fix_cleans_shape(world, "nominal_filter", shape)
        assert not learner.fix_cleans_shape(world, "sense_select", shape)
        assert not learner.fix_cleans_shape(world, "none", shape)
        assert wikt.wiktionary_pos("producing", "en") == []
    finally:
        world.close()
