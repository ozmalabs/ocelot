import json
from pathlib import Path

from scripts.qwen_panel_failure_taxonomy import classify
from scripts.qwen_bulk_conversation_panel import (
    _Clone,
    _clarification_cue_present,
    _has_double_value_function,
    _option_alias_present,
    _temporal_order_ok,
    _trusted_claim_verdict,
    _preference_recommendation,
)


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "evaluation/reports/qwen_persistent_profile_migration_post_panel_20261217.json"


def test_panel_records_terminal_silence_without_waiting_for_another_reply():
    from unittest.mock import Mock

    clone = Mock()
    clone.trace_events = []
    clone.process.poll.return_value = None
    clone.post.return_value = {'turn_id': 17}
    clone.get.side_effect = [
        {'status': 'no_response_expected', 'reply_expected': False},
        {'trace': {'outcome': 'not_expected'}},
    ]
    assert _Clone.chat(clone, 'No.') == ''
    event, = clone.trace_events
    assert event['turn_status'] == 'no_response_expected'
    assert event['trace']['outcome'] == 'not_expected'
    assert clone.get.call_args.args[0] == '/api/chat/turns/17/trace'


def test_frozen_baseline_taxonomy_separates_gate_false_negatives_from_capability():
    result = classify(FROZEN)
    assert result["results"] == {
        "total": 95,
        "passed": 50,
        "failed": 45,
        "evaluator_false_negatives": 7,
        "capability_gaps": 38,
    }
    assert result["evaluator_false_negative_subkinds"] == {
        "double_value_return_parentheses": 3,
        "quoted_reference_clarification_cue": 1,
        "temporal_ordering_without_literal_first": 2,
        "unambiguous_express_train_alias": 1,
    }
    assert result["capability_gap_subkinds"] == {
        "echo_receipt": 11,
        "generic_acknowledgement": 8,
        "misapplied_prior_context_lookup": 18,
        "whole_turn_cascade_from_failed_partner": 1,
    }
    assert result["diagnostic_gate_fix_ceiling_not_capability_credit"] == {
        "would_pass_if_only_evaluator_gates_changed": 57,
        "capability_credit": 0,
        "note": ("Gate-only fixes are reported as a diagnostic ceiling; "
                 "they never count as capability growth."),
    }
    assert all(row["classification"] in {
        "evaluator_false_negative", "capability_gap"} for row in result["rows"])
    assert sum(1 for row in result["rows"]
               if row["classification"] == "evaluator_false_negative") == 7


def test_gate_hygiene_preserves_semantic_strictness():
    assert _has_double_value_function(
        "def double_value(y):\n    return (y * 2)")
    assert _has_double_value_function(
        "def double_value(y):\n    return (2 * y)")
    assert not _has_double_value_function(
        "def double_value(y):\n    return (y * 3)")
    assert not _has_double_value_function(
        "def double_value(y):\n    return y + 2")
    assert not _has_double_value_function("double_value(y) returns twice y")

    prompt = ('Use only this note: A brought 2 items; B brought 3 items. '
              'In "Zoe locked the car after Tariq loaded the bags", say '
              "which event happened first")
    assert _temporal_order_ok(
        prompt,
        "Temporal question: Earliest to latest: Tariq loaded the bags, "
        "then Zoe locked the car.", ("Tariq loaded the bags", "first"))
    assert not _temporal_order_ok(
        prompt,
        "Temporal question: Earliest to latest: Zoe locked the car, "
        "then Tariq loaded the bags.", ("Tariq loaded the bags", "first"))
    assert not _temporal_order_ok(
        prompt, "Temporal question: Tariq loaded the bags.", (
            "Tariq loaded the bags", "first"))

    assert _clarification_cue_present("What do you mean by 'it'?")
    assert _clarification_cue_present("Which item do you mean?")
    assert not _clarification_cue_present("understood")

    prior = ("Compare ferry ($6, 50 minutes) and express train ($11, 24 minutes). "
             "Recommend the cheaper option and give one time tradeoff.")
    assert _option_alias_present(
        "train is the better fit under your updated priority: 24 minutes",
        "express train", prior)
    assert not _option_alias_present("bus is the better fit", "express train", prior)
    ambiguous = "Compare train ($6, 50 minutes) and express train ($11, 24 minutes)."
    assert not _option_alias_present("train is better", "express train", ambiguous)
    assert _option_alias_present(
        "express train is better", "express train", ambiguous)

    # Other evidence-sensitive gates stay strict.
    assert _trusted_claim_verdict(
        "Yes, the claim is supported; the notice says 6 pm.", should_be_supported=True)
    assert not _trusted_claim_verdict(
        "Yes, the claim is supported; the notice says 6 pm.", should_be_supported=False)
    assert not _trusted_claim_verdict("understood", should_be_supported=True)
    assert _preference_recommendation(
        "Choose the bike: $13 cheaper, 27 minutes slower.", prioritize_cost=True)
    assert not _preference_recommendation(
        "Choose the bike: $13 cheaper, 27 minutes slower.", prioritize_cost=False)
