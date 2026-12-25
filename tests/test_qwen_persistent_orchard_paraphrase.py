import copy
import json
from pathlib import Path

import pytest

from scripts.qwen_persistent_orchard_paraphrase_train import (
    _json_object, validate_lesson,
)


ROOT = Path(__file__).resolve().parents[1]
TEACHER = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_teacher_20261217.json"
PREDICTION = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-prediction.json"
TRAINING = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-training.json"


def _base_lesson() -> dict:
    response = json.loads(TEACHER.read_text())["response"]
    return _json_object(response)


def test_prediction_and_adoption_records_are_complete_and_rules_reload():
    prediction = json.loads(PREDICTION.read_text())
    training = json.loads(TRAINING.read_text())
    assert prediction["status"] == "completed"
    assert prediction["qwen_connected"] is False
    assert prediction["qwen_calls"] == 0
    assert prediction["rule_count_preserved"] is True
    assert prediction["rules_before"] == prediction["rules_after"] == 569
    assert prediction["observed_exchanges"]["turn1"]["reply"] == (
        "That is reported speech about 'pretty'. Who was the source, "
        "and can we get a direct or checked example?")
    assert prediction["observed_exchanges"]["turn1"]["stance"] == "reported_speech"
    assert prediction["observed_exchanges"]["turn1"]["alias"] == "pretty"
    assert prediction["observed_corrections"] == []
    assert prediction["predictions"]["possessive_certainty"][
        "predicted_commitment"] == "assertion"
    assert prediction["predictions"]["pronoun_source_binding"][
        "predicted_reported_source"] == "she"
    assert prediction["predictions"]["quoted_same_speaker_repair"][
        "observed_applied_corrections"] == 0

    assert training["status"] == "completed"
    assert training["full_rule_reload_pass"] is True
    assert training["rules_before"] == training["rules_after_reload"] == 569
    assert training["teacher_tokens"]["prompt"] == 1385
    assert training["teacher_tokens"]["completion"] == 2322
    constructions = {
        row["construction_key"]: row
        for row in training["new_constructions_after_reload"]}
    assert set(constructions) == {
        "POSSESSIVE_CERTAINTY", "PRONOUN_INHERITED_REPORT"}
    assert constructions["POSSESSIVE_CERTAINTY"]["status"] == "retained"
    assert constructions["POSSESSIVE_CERTAINTY"][
        "commitment_source_anchor"] == "possessive_participant"
    assert constructions["PRONOUN_INHERITED_REPORT"]["status"] == "retained"
    assert constructions["PRONOUN_INHERITED_REPORT"][
        "commitment_source_anchor"] == "inherited_pronoun_participant"
    quoted = training["new_quoted_repair_constructions_after_reload"]
    assert len(quoted) == 1
    assert quoted[0]["construction_key"] == "QUOTED_SAME_SPEAKER_REPAIR"
    assert quoted[0]["status"] == "retained"
    assert quoted[0]["supporting_example_count"] == 2
    statuses = {name: row["status"] for name, row in
                training["predictions_after_adoption"].items()}
    assert statuses == {
        "possessive_certainty": "corrected",
        "pronoun_source_binding": "corrected",
        "quoted_same_speaker_repair": "corrected",
    }


def test_false_or_malformed_teacher_lessons_are_rejected():
    valid = _base_lesson()
    validate_lesson({"response": json.dumps(valid)})

    def mutate(name, fn):
        data = copy.deepcopy(valid)
        fn(data)
        with pytest.raises(ValueError, match="."):
            validate_lesson({"response": json.dumps(data)})
        return name

    variants = [
        ("single_possessive_example", lambda d: d["possessive_certainty"][
            "examples"].__setitem__(slice(None), d["possessive_certainty"][
                "examples"][:1])),
        ("possessive_wrong_binding", lambda d: d["possessive_certainty"].__setitem__(
            "source_binding", "inherit_previous_clause_subject")),
        ("possessive_same_source_twice", lambda d: d["possessive_certainty"][
            "examples"][1].__setitem__("source", d["possessive_certainty"][
                "examples"][0]["source"])),
        ("possessive_missing_uncertainty_control",
         lambda d: d["possessive_certainty"].pop("uncertainty_control")),
        ("possessive_observed_content", lambda d: d["possessive_certainty"][
            "examples"][0].__setitem__("wrapped",
                                       "Priya's pretty sure the north store is safe")),
        ("pronoun_wrong_binding", lambda d: d["pronoun_source_binding"].__setitem__(
            "source_binding", "inherit_any_previous_source")),
        ("pronoun_single_example", lambda d: d["pronoun_source_binding"][
            "examples"].__setitem__(slice(None), d["pronoun_source_binding"][
                "examples"][:1])),
        ("pronoun_name_in_prefix", lambda d: d["pronoun_source_binding"][
            "examples"][0].__setitem__(
                "wrapped", "Asha says the ranger changed the route")),
        ("pronoun_missing_non_report_control",
         lambda d: d["pronoun_source_binding"].pop("non_report_control")),
        ("quoted_single_example", lambda d: d["quoted_repair"][
            "examples"].__setitem__(slice(None), d["quoted_repair"][
                "examples"][:1])),
        ("quoted_wrong_alignment", lambda d: d["quoted_repair"][
            "examples"][0].__setitem__("alignment", "ambiguous_quote")),
        ("quoted_missing_ambiguous_control",
         lambda d: d["quoted_repair"].pop("ambiguous_quote_control")),
        ("quoted_different_speaker_same",
         lambda d: d["quoted_repair"]["different_speaker_quote_control"].__setitem__(
             "repair_speaker", d["quoted_repair"][
                 "different_speaker_quote_control"]["earlier_speaker"])),
    ]
    for name, fn in variants:
        mutate(name, fn)
