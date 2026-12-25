import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/curricula/qwen_conversation_task_families_v2.json"
REPORT = ROOT / "evaluation/reports/qwen_conversation_task_families_v2_eval_20261218.json"


def test_v2_manifest_is_fresh_prefrozen_breadth_beyond_v1():
    v1 = json.loads((ROOT / "data/curricula/qwen_conversation_task_families_v1.json").read_text())
    v2 = json.loads(MANIFEST.read_text())
    assert v2["schema"] == "qwen_conversation_task_families.v2"
    assert len(v2["cases"]) == 24
    assert len(v2["negative_controls"]) == 2
    # Follow-up instructions can reuse generic wording, but every full
    # (setup, prompt) case is new and no v1 case is copied.
    v1_cases = {(c.get("setup"), c["prompt"]) for c in v1["cases"]}
    v2_cases = {(c.get("setup"), c["prompt"]) for c in v2["cases"]}
    assert not (v1_cases & v2_cases)
    assert len({c["id"] for c in v2["cases"]}) == 24
    assert {c["family"] for c in v2["cases"]} >= {
        "summarization", "context_followup", "structured_json", "comparison",
        "priority", "preference_update", "planning", "code_debugging",
        "code_edge_followup", "evidence_judgement", "social",
        "polite_rewrite", "rewrite_refinement", "clarification"}


def test_v2_fresh_breadth_passes_qwen_free_with_matched_controls():
    report = json.loads(REPORT.read_text())
    assert report["qwen_connected"] is False
    assert report["qwen_calls"] == 0
    assert report["post_reload"] is True
    assert report["passed"] is True
    assert all(report["checks"].values())
    arms = report["arms"]
    for arm in ("trained", "no_teaching", "restored",
                "transcript_only", "consolidation_disabled"):
        assert arms[arm]["meta"]["reloaded"] is True
        assert arms[arm]["passed"] == arms[arm]["total"] == 24
        assert arms[arm]["negative_passed"] == arms[arm]["negative_total"] == 2
    assert arms["withdrawn"]["meta"]["rule_present"] is False
    assert arms["withdrawn"]["withdrawn_control_passed"] is True
    assert arms["withdrawn"]["passed"] == 0
