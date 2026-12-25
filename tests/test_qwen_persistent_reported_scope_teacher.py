import json
from pathlib import Path

from scripts.qwen_persistent_reported_scope_teacher import FAILURE, prompt
from scripts.qwen_persistent_reported_scope_train import validate_lesson


ROOT = Path(__file__).resolve().parents[1]


def test_teacher_prompt_is_grounded_in_actual_jabberwock_failure():
    text = " ".join(prompt().split())
    assert FAILURE in text
    assert "ERROR: no communicative response could be generated." in text
    assert "does not establish that Marcus has confirmed anything" in text
    assert "the correction marker" in text.casefold()


def test_frozen_heldout_scenarios_are_not_disclosed_to_teacher():
    text = prompt().casefold()
    for name in ("qwen_persistent_reported_scope_v1.json",
                 "qwen_persistent_reported_scope_v2.json",
                 "qwen_persistent_reported_scope_v3.json"):
        manifest = json.loads((ROOT / "data/curricula" / name).read_text())
        heldout = [case for case in manifest["cases"]
                   if case["split"] == "heldout"]
        assert len(heldout) >= 4
        for case in heldout:
            for turn in case["turns"]:
                assert turn.casefold() not in text


def _lesson():
    rows = [
        {"construction": "SUBJECT_INHERITED_REPORT", "source": "Asha",
         "context_before": "Asha thinks the footpath is closed.",
         "assertion": "the ranger changed the route",
         "wrapped": "says the ranger changed the route",
         "commitment": "reported_speech",
         "source_binding": "inherit_previous_clause_subject"},
        {"construction": "SUBJECT_INHERITED_REPORT", "source": "Ravi",
         "context_before": "Ravi doubts the north gate is open.",
         "assertion": "the west gate opens at dawn",
         "wrapped": "says the west gate opens at dawn",
         "commitment": "reported_speech",
         "source_binding": "inherit_previous_clause_subject"},
    ]
    return {"response": json.dumps({"examples": rows,
        "explicit_source_contrast": {"source": "Omar"},
        "non_report_control": {"source": None}})}


def test_lesson_accepts_only_distinct_source_anchored_contrasts():
    _, examples = validate_lesson(_lesson())
    assert len(examples) == 2
    assert {row["source"] for row in examples} == {"Asha", "Ravi"}
    assert all(row["semantic_effect"]["source_binding"]
               == "inherit_previous_clause_subject" for row in examples)


def test_lesson_rejects_one_example_or_changed_source_binding():
    lesson = _lesson()
    data = json.loads(lesson["response"])
    data["examples"] = data["examples"][:1]
    lesson["response"] = json.dumps(data)
    try:
        validate_lesson(lesson)
    except ValueError as exc:
        assert "two complete" in str(exc)
    else:
        raise AssertionError("single-example lesson was accepted")

    lesson = _lesson()
    data = json.loads(lesson["response"])
    data["examples"][1]["source_binding"] = "inherit_any_previous_source"
    lesson["response"] = json.dumps(data)
    try:
        validate_lesson(lesson)
    except ValueError as exc:
        assert "operation contract" in str(exc)
    else:
        raise AssertionError("unrecognized source binding was accepted")
