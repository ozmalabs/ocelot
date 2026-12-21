"""Production-path tests for attributed conversational memory and recall."""
from __future__ import annotations

import pytest

pytest.importorskip("substrate_rs")

import substrate.world_adapter as world_adapter
from substrate.world_adapter import WorldAdapter


def _attrs(agent, node):
    return agent.s.node(node)["attrs"]


def _edge(agent, source, edge_type):
    return list(agent.inner.neighbours(source, edge_type))


def test_ordinary_inbound_turn_binds_attributed_typed_episode_once():
    agent = WorldAdapter()
    message = agent.ingest_turn(
        "The blue tent fits four people.", speaker="Qwen")
    event = next(event for event in agent.s.nodes("EpisodicEvent")
                 if _attrs(agent, event).get("source_message_id")
                 == int(message.value))

    assert _attrs(agent, event)["observation_status"] == "observed"
    assert _attrs(agent, event)["provenance_kind"] == "perceived"
    assert _attrs(agent, event)["state_kind"] == "attributed_conversation_utterance"
    assert _attrs(agent, event)["claim_status"] == (
        "attributed_speech_not_verified_world_fact")
    assert _edge(agent, event, "describes_message") == [message]
    assert len(_edge(agent, event, "in_context")) == 1
    assert len(_edge(agent, event, "instantiates_schema")) == 1
    assert _edge(agent, agent.agent, "experienced_event") == [event]

    agent.tick()
    episodes = [episode for episode in agent.s.nodes("Episode")
                if _attrs(agent, episode).get("memory_architecture")
                == "episodic_working_memory_v1"]
    assert len(episodes) == 1
    assert _edge(agent, episodes[0], "bound_event") == [event]
    assert _attrs(agent, episodes[0])["observation_status"] == "not_observed"


def test_graph_recall_quotes_prior_message_after_save_and_reload(tmp_path):
    agent = WorldAdapter()
    original = agent.ingest_turn(
        "The blue tent fits four people.", speaker="Qwen")
    agent.tick()
    checkpoint = tmp_path / "conversation-memory.save"
    agent.save(checkpoint)

    resumed = WorldAdapter.load(checkpoint)
    question = resumed.ingest_turn(
        "What did I say about the tent?", speech_act="question",
        speaker="Qwen")
    resumed.comprehend()
    resumed.tick()
    reply = resumed.release_graph_selected_response(question)

    assert _edge(resumed, question, "follows_turn") == [original]
    assert reply == "Your previous message said: “The blue tent fits four people.”"
    assert resumed.graph_turn_reply(question) == reply
    assert resumed.graph_turn_reply_outcome(question) == "reply_ready"

    requests = _edge(resumed, question, "requested_conversation_recall")
    assert len(requests) == 1
    assert _attrs(resumed, requests[0])["status"] == "completed"
    candidate = _edge(resumed, requests[0], "has_recall_candidate")[0]
    assert _attrs(resumed, candidate)["provenance_kind"] == "recalled"
    assert _attrs(resumed, candidate)["observation_status"] == "not_observed"
    receipts = _edge(resumed, question, "has_conversation_recall")
    assert len(receipts) == 1
    assert _attrs(resumed, receipts[0])["world_claim_status"] == "not_asserted"
    assert _edge(resumed, receipts[0], "quotes_source_message") == [original]
    assert any(_edge(resumed, reply_node, "grounded_by_conversation_recall")
               == receipts
               for reply_node in resumed.agent_outbound_replies_to(question))


def test_unrelated_question_does_not_create_conversation_recall():
    agent = WorldAdapter()
    agent.ingest_turn("The blue tent fits four people.", speaker="Qwen")
    agent.tick()
    question = agent.ingest_turn(
        "What is the weather forecast?", speech_act="question",
        speaker="Qwen")
    agent.comprehend()
    agent.tick()

    agent.release_graph_selected_response(question)
    assert _edge(agent, question, "requested_conversation_recall") == []


def test_conversation_trace_storage_evicts_old_unreplayed_entries(monkeypatch):
    monkeypatch.setattr(world_adapter, "MAX_CONVERSATION_EPISODIC_EVENTS", 2)
    agent = WorldAdapter()
    first = agent.receive_utterance("The blue tent is ready.", speaker="Qwen")
    agent.tick()
    second = agent.receive_utterance("The red map is ready.", speaker="Qwen")
    agent.tick()
    third = agent.receive_utterance("The green bag is ready.", speaker="Qwen")
    current_events = [event for event in agent.s.nodes("EpisodicEvent")
                      if _attrs(agent, event).get("state_kind")
                      == "attributed_conversation_utterance"]

    assert len(current_events) == 2
    remaining_source_ids = {
        _attrs(agent, event).get("source_message_id") for event in current_events
    }
    assert int(first.value) not in remaining_source_ids
    assert int(second.value) in remaining_source_ids
    assert _attrs(agent, third)["conversation_memory_admission_status"] == "retained"


def test_capacity_refuses_new_trace_when_all_old_episodes_support_learning(monkeypatch):
    monkeypatch.setattr(world_adapter, "MAX_CONVERSATION_EPISODIC_EVENTS", 2)
    agent = WorldAdapter()
    messages = []
    for text in ("The blue tent is ready.", "The red map is ready."):
        message = agent.receive_utterance(text, speaker="Qwen")
        agent.tick()
        messages.append(message)
    episodes = [episode for episode in agent.s.nodes("Episode")
                if _attrs(agent, episode).get("memory_architecture")
                == "episodic_working_memory_v1"]
    for episode in episodes:
        support = agent.s.add_node("SemanticSupport", {"status": "supported"})
        agent.inner.add_edge_unchecked(support, "supported_by_episode", episode)

    third = agent.receive_utterance("The green bag is ready.", speaker="Qwen")
    events = [event for event in agent.s.nodes("EpisodicEvent")
              if _attrs(agent, event).get("state_kind")
              == "attributed_conversation_utterance"]

    assert len(events) == 2
    assert _attrs(agent, third)["conversation_memory_admission_status"] == (
        "capacity_refused_retained_learning")
