"""Selection checks use synthetic history. No downloaded tests are required."""
import subprocess

from evaluation.repository_coding.transfer import native_selection as study


def test_reserve_both_sides_and_do_not_reuse_an_eligible_commit(monkeypatch):
    rows = [dict(id=key, parent=parent) for key, parent in (
        ("a", "z"), ("b", "a"), ("c", "z"), ("d", "b"), ("e", "d"),
        ("f", "y"), ("g", "w"), ("h", "x"), ("i", "p"))]
    pending = study.unused(rows, {0})
    assert [row["id"] for row in pending] == list("defghi")
    seen = []

    def admit(repo, row, six):
        seen.append(row["id"])
        if row["id"] == "f":
            return "no parent failure"
        if row["id"] == "g":
            raise subprocess.TimeoutExpired("test", 1)
        return row

    monkeypatch.setattr(study, "LIMIT", 2)
    monkeypatch.setattr(study.prepare, "check", admit)
    selected, rejected = study.select(None, None, pending)
    assert seen == list("dfgh")
    assert selected == [rows[3], rows[7]]
    assert rejected == [["e", "reused revision"], ["f", "no parent failure"], ["g", "TimeoutExpired"]]
