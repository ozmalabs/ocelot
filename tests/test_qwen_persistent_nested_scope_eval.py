import json
from pathlib import Path

from scripts.qwen_persistent_nested_scope_eval import run


def test_reversed_nested_attitudes_survive_reload_and_scope_withdrawal(tmp_path: Path):
    output = tmp_path / "nested-scope.json"
    report = run(output)

    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["score"] == {
        "trained": {"passed": 2, "total": 2},
        "no_teaching": {"passed": 2, "total": 2},
        "withdrawn": {"passed": 2, "total": 2},
        "restored": {"passed": 2, "total": 2},
        "transcript_only": {"passed": 2, "total": 2},
    }
    for row in report["results"]:
        if row["arm"] in {"trained", "restored"}:
            assert all(row["checks"].values())
            assert row["post_reload"] and row["qwen_disconnected"]
