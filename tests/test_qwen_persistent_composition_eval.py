import json
from pathlib import Path

from scripts.qwen_persistent_composition_eval import run


def test_heldout_composition_binds_it_across_clauses_and_reload(tmp_path: Path):
    output = tmp_path / "composition.json"
    report = run(output)

    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["score"] == {"passed": 5, "total": 5}
    by_arm = {row["arm"]: row for row in report["arms"]}
    for arm in ("trained", "restored"):
        row = by_arm[arm]
        assert row["route"] == "persistent_conversation_graph"
        assert "the museum opens on saturday" in row["answer"].casefold()
        binding, = row["reference_bindings_after_reload"]
        assert binding["attrs"]["pronoun"] == "it"
        assert binding["attrs"]["antecedent_surface"] == "the museum"
        assert "the museum opens on saturday" in binding["bound_content"].casefold()
        assert "the museum opens on friday" in binding["antecedent_content"].casefold()
    for arm in ("no_teaching", "withdrawn", "transcript_only"):
        row = by_arm[arm]
        assert row["route"] != "persistent_conversation_graph"
        assert not row["reference_bindings_after_reload"]
        assert "the museum opens on saturday" not in row["answer"].casefold()
    assert by_arm["transcript_only"]["propositions_after_reload_before_query"] == 0
