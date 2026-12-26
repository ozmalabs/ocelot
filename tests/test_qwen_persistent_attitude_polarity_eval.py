import json
from pathlib import Path

from scripts.qwen_persistent_attitude_polarity_eval import run


def test_attitude_polarity_is_compositional_and_survives_reload(tmp_path: Path):
    output = tmp_path / "attitude-polarity.json"
    report = run(output)

    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["passed"]
    assert report["scores"] == {
        "trained": {"passed": 4, "total": 4},
        "no_teaching": {"passed": 4, "total": 4},
        "withdrawn": {"passed": 4, "total": 4},
        "restored": {"passed": 4, "total": 4},
        "transcript_only": {"passed": 4, "total": 4},
    }

    trained = {row["case_id"]: row for row in report["results"]
               if row["arm"] == "trained"}
    assert trained["positive_belief"]["target_graph_polarity"] == "affirmed"
    assert trained["negated_belief"]["target_graph_polarity"] == "negated"
    assert trained["belief_in_negative_content"]["target_graph_polarity"] == "affirmed"
    assert trained["denial_not_nonbelief"]["target_graph_commitment"] == "denial"
    for row in trained.values():
        assert row["answer_route"] == "persistent_conversation_graph"
        assert row["answer_evidence_linked_to_turn"]
        assert row["rules_before_reload"] == row["rules_after_reload"]

    withdrawn = {row["case_id"]: row for row in report["results"]
                 if row["arm"] == "withdrawn"}
    assert withdrawn["positive_belief"]["target_graph_commitment"] is None
    assert withdrawn["negated_belief"]["target_graph_commitment"] is None
    assert withdrawn["denial_not_nonbelief"]["target_graph_commitment"] == "denial"
