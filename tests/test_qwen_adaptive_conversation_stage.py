"""Offline gates for the adaptive local-Qwen developmental stage."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from domains.dialogue_relation_learning import _match_alias_query

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")
SPEC = importlib.util.spec_from_file_location(
    "qwen_adaptive_conversation_stage",
    ROOT / "scripts/qwen_adaptive_conversation_stage.py")
stage = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(stage)


def test_replay_only_mode_does_not_contact_qwen(tmp_path, monkeypatch):
    import json

    prior = tmp_path / "prior.json"
    prior.write_text(json.dumps({
        "model_calls": 30,
        "cost": {"qwen_prompt_tokens": 100, "qwen_completion_tokens": 20},
        "adaptive_episode": {"dialogue": []},
    }))
    monkeypatch.setattr(stage, "_replay_previous_attempt", lambda *_: {
        "verdict": "retained_transfer_pass",
        "new_qwen_generations": 0,
        "held_out_evaluation": {"checks": {"transfer": True}},
    })
    report = stage.run(tmp_path / "replay.json", prior, replay_only=True)
    assert report["qwen_connected"] is False
    assert report["cost"]["new_qwen_generations"] == 0
    assert report["verdict"] == "retained_transfer_pass"
    assert report["parser_repair_replay"]["new_qwen_generations"] == 0


def test_adaptive_episode_checkpoints_actual_transcript_after_each_turn(
        tmp_path, monkeypatch):
    import json

    class Agent:
        def converse(self, text, speaker):
            return f"reply to: {text}"

    class Teacher:
        pass

    monkeypatch.setattr(stage, "EXCHANGES_PER_EPISODE", 2)
    monkeypatch.setattr(stage, "GENERATION_BUDGET", 2)
    monkeypatch.setattr(stage, "_partner_turn", lambda *_: (
        "A natural partner turn.", {"usage": {"prompt_tokens": 3,
                                                  "completion_tokens": 4}}))
    checkpoint = tmp_path / "transcript.json"
    episode = stage._run_episode(
        trial="test", agent=Agent(), teacher=Teacher(), call_dir=tmp_path,
        generation_counter=[0], checkpoint=checkpoint)
    saved = json.loads(checkpoint.read_text())
    assert episode["completed_exchanges"] == 2
    assert saved["completed_exchanges"] == 2
    assert len(saved["dialogue"]) == 2
    assert saved["dialogue"][0]["partner_utterance"] == "A natural partner turn."


def test_mixed_facts_are_order_invariant_and_follow_the_trained_meaning():
    rows = stage._matched_mixed_order_matrix()
    assert len(rows) == 4
    for meaning, expected in (("capacity", "7 guests."),
                              ("count", "3 doors.")):
        branch = [row for row in rows if row["trained_meaning"] == meaning]
        assert len(branch) == 2
        assert {row["reply"] for row in branch} == {expected}
        assert len({row["fact_order"] for row in branch}) == 2
        assert all(row["selected_plans"][0]["mapping"]["relation_key"]
                   == row["trained_relation"] for row in branch)


@pytest.mark.parametrize("text,parser_id", [
    ("What is Zeta's glim?", "possessive_what_is"),
    ("What's Zeta's glim again?", "possessive_what_is"),
    ("Remind me what is Zeta's glim?", "possessive_what_is"),
    ("What does Zeta's glim mean?", "possessive_what_means"),
    ("After all that, what is Zeta's glim again?",
     "delayed_named_reference"),
])
def test_alias_query_parser_accepts_surface_paraphrases(text, parser_id):
    actual, match = _match_alias_query(text)
    assert actual == parser_id
    assert match.group("entity").casefold() == "zeta"
    assert match.group("alias").casefold() == "glim"


def test_explicit_alias_equivalence_sentence_becomes_attributed_provisional_evidence():
    from scripts.qwen_semantic_acquisition_experiment import _boot

    agent = _boot(scheduler=True, learner=True)
    agent.converse(
        "Kora's four glim means four guests.", speaker="QwenPartner")
    evidence = list(agent.s.nodes("DialogueRelationEvidence"))
    assert len(evidence) == 1
    attrs = agent.s.node(evidence[0])["attrs"]
    assert attrs["entity_key"] == "kora"
    assert attrs["alias"] == "glim"
    assert attrs["relation_key"] == "capacity:guest"
    assert attrs["quantity"] == 4.0
    assert attrs["status"] == "provisional"
    assert attrs["source_speaker"] == "QwenPartner"
    assert attrs["claim_status"] == "attributed_speech_not_verified_world_fact"
    assert attrs["parser_id"] == "entity_possessive_alias_equivalence_v1"


def test_parser_replays_natural_coordinated_and_elliptical_qwen_utterances():
    from scripts.qwen_semantic_acquisition_experiment import _boot
    from domains.dialogue_relation_learning import (
        observe_turn, release_relation_claim_clarification,
    )

    agent = _boot(scheduler=True, learner=True)
    utterances = (
        'So for our overnight, the notes say Kora sleeps four, Mira six, '
        'and Pavo three — do you remember what "glim" meant to the group?',
        "Fair enough — 'glim' is just their shorthand for sleeping capacity, "
        "so Kora's four glim means four guests.",
        "Sure — a place's 'glim' is just how many guests it can sleep, so "
        "Kora's four glim means four people.",
        "No problem, let's skip the jargon then — Mira's the biggest at six, "
        "so if we split people up, that's the one with the most room.",
        "That message didn't come through — anyway, someone in the group said "
        "Kora sleeps nine, which contradicts the four in my notes.",
    )
    messages = []
    for text in utterances:
        message = agent.s.add_node("Message", {
            "from": "interlocutor", "text": text,
        })
        event = agent.s.add_node("EpisodicEvent", {
            "source_message_id": int(message.value),
        })
        speaker = agent.s.add_node("Speaker", {"name": "QwenPartner"})
        agent.inner.add_edge_unchecked(agent.agent, "experienced_event", event)
        agent.inner.add_edge_unchecked(event, "describes_message", message)
        agent.inner.add_edge_unchecked(message, "sent_by", speaker)
        observe_turn(agent, message, text)
        messages.append(message)
    acknowledgement = release_relation_claim_clarification(
        agent, messages[0])
    assert "doesn't confirm" in acknowledgement.casefold()
    assert "glim" in acknowledgement
    assert "different item" in acknowledgement.casefold()
    evidence = list(agent.s.nodes("DialogueRelationEvidence"))
    attrs = [agent.s.node(node)["attrs"] for node in evidence]
    assert {row["entity_key"] for row in attrs} >= {"kora", "mira", "pavo"}
    assert any(row["parser_id"] == "coordinated_elliptical_sleeping_capacity_v1"
               and row["unit"] == "guest" and row["alias"] == ""
               and row["alias_link_stance"] == "question" for row in attrs)
    assert any(row["parser_id"] == "entity_possessive_alias_equivalence_v1"
               and row["alias"] == "glim"
               and row["alias_link_stance"] == "assertion" for row in attrs)
    assert any(row["parser_id"] == "elliptical_comparative_capacity_v1"
               and row["entity_key"] == "mira" for row in attrs)
    assert any(row["parser_id"] == "unitless_sleep_capacity_with_prior_frame_v1"
               and row["quantity"] == 9.0 for row in attrs)
    agent.inner.run_rules(max_steps=1000)
    kora = [row for row in attrs if row["entity_key"] == "kora"]
    assert len(kora) >= 2
    assert all(row["claim_status"] ==
               "attributed_speech_not_verified_world_fact" for row in kora)
    refreshed = [agent.s.node(node)["attrs"] for node in evidence]
    conflicting_kora = [row for row in refreshed if row["entity_key"] == "kora"]
    assert any(row["quantity"] == 4.0 and row["status"] == "disputed"
               for row in conflicting_kora)
    assert any(row["quantity"] == 9.0 and row["status"] == "disputed"
               for row in conflicting_kora)


def test_qwen_possessive_alias_count_needs_an_independent_source_before_transfer(tmp_path):
    from scripts.qwen_semantic_acquisition_experiment import (
        _boot, _idle, _summary,
    )
    from substrate.world_adapter import WorldAdapter

    learner = _boot(scheduler=True, learner=True)
    utterance = (
        "For the overnight, I'm thinking about how many glims each spot has "
        "— Kora's four, Mira's six, Pavo's three — and I'd double-check "
        "before booking.")
    learner.converse(utterance, speaker="QwenPartner")
    evidence = [learner.s.node(node)["attrs"]
                for node in learner.s.nodes("DialogueRelationEvidence")]
    assert {row["entity_key"] for row in evidence} == {"kora", "mira", "pavo"}
    assert all(row["relation_key"] == "count:glim" for row in evidence)
    assert all(row["alias"] == "glim" for row in evidence)
    assert all(row["parser_id"] == "coordinated_possessive_alias_count_v1"
               for row in evidence)
    _idle(learner, epochs=64)
    summary = _summary(learner)
    assert not summary["mappings"]
    assert len({row["source_message_id"] for row in evidence}) == 1
    checkpoint = tmp_path / "possessive-count.save"
    learner.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    restored.converse("Zeta has seven glims.", speaker="HeldOutEvaluator")
    reply = restored.converse(
        "What is Zeta's glim?", speech_act="question", speaker="HeldOutEvaluator")
    assert "glim" in reply.casefold() and "grounded meaning" in reply.casefold()
    assert not list(restored.s.nodes("DialogueRelationAnswerPlan"))
    assert len(list(restored.s.nodes("DialogueRelationClarificationPlan"))) == 1


def test_wrapped_and_coordinated_capacity_facts_are_attributed_without_inventing_alias():
    from scripts.qwen_semantic_acquisition_experiment import _boot

    agent = _boot(scheduler=True, learner=True)
    agent.converse(
        "Hmm, the notes say Kora sleeps four, Mira six, Pavo three, so "
        "should we sort sleeping arrangements first?", speaker="QwenPartner")
    evidence = [agent.s.node(node)["attrs"]
                for node in agent.s.nodes("DialogueRelationEvidence")]
    assert {row["entity_key"] for row in evidence} >= {"kora", "mira", "pavo"}
    assert all(row["alias"] == "" for row in evidence)
    assert all(row["evidence_kind"] == "quantity_fact" for row in evidence)
    assert all(row["source_speaker"] == "QwenPartner" for row in evidence)
    assert not list(agent.s.nodes("DialogueRelationMapping"))


def test_withdrawal_and_restoration_reuse_identical_mixed_inputs(tmp_path):
    from scripts.qwen_semantic_acquisition_experiment import (
        TRAIN, _boot, _idle, _summary, _teach,
    )
    from substrate.world_adapter import WorldAdapter

    learner = _boot(scheduler=True, learner=True)
    _teach(learner, TRAIN)
    _idle(learner, epochs=16)
    checkpoint = tmp_path / "trained.save"
    learner.save(checkpoint)
    training_summary = _summary(learner)
    fake_episode = {"dialogue": []}
    controls, heldout = stage._evaluate_saved_learner(
        checkpoint, tmp_path, training_summary, [], fake_episode)
    assert heldout["verdict"] == "retained_transfer_pass"
    assert all(heldout["checks"].values())
    identical = heldout["withdrawal_and_restoration_same_input"]
    assert identical["identical_inputs"] is True
    assert identical["withdrawn"]["outcome"] == "useful_clarification"
    assert identical["restored"]["reply"] == "7 guests."
    assert controls["no_teaching"]["outcome"] == "useful_clarification"
    assert controls["consolidation_disabled"]["held_out"]["outcome"] == "useful_clarification"
