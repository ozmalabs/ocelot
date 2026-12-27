"""Controls for sampling and sealing the whole-file comparison."""
import subprocess

import pytest

from evaluation.repository_coding.transfer import sibling_history as history


def test_only_one_edited_implementation_and_direct_test_modules_qualify():
    source = "src/ozagia/maps.py"
    test = "tests/test_maps.py"
    rows = {source: (3, 2), test: (1, 0), "README.md": (9, 0)}
    assert history.classify("ozagia", rows) == dict(source=source, tests=[test], added=3, deleted=2, outside=1)
    for sizes in [(0, 1), (1, 0), (50, 15), None]:
        assert history.classify("ozagia", {**rows, source: sizes}) == "size"
    for changes in ({**rows, test: (0, 2)}, {**rows, "src/ozagia/more.py": (4, 1)},
                    {source: (2, 1), "tests/nested/test_cases.py": (12, 0)}):
        assert history.classify("ozagia", changes) == "scope"
    pair = {"scripts/measure.py": (1, 63), "scripts/test_measure.py": (12, 0)}
    assert history.classify("ozmaos", pair)["source"] == "scripts/measure.py"
    assert history.classify("ozma", pair) == "scope"


def test_style_and_inventory_reject_duplicates_and_incomplete_observations():
    source = "import pytest\nfrom unittest import TestCase\nclass T(TestCase): pass\ndef test_f(): pass"
    assert history.style(history.tree(source))[:3] == (True, True, True)
    assert history.results({"passed": ["a"], "failed": ["b"]}) == {"a": True, "b": False}
    for row in [{"invalid": "timeout"}, {"passed": [], "failed": []}, {"passed": ["x"], "failed": ["x"]}]:
        with pytest.raises(ValueError):
            history.results(row)


def test_counts_earlier_revisions_and_exclusions_before_deterministic_order(tmp_path, monkeypatch):
    def git(*args):
        return subprocess.check_output(
            ["git", "-C", tmp_path, "-c", "user.name=Example", "-c", "user.email=example@example.invalid",
             "-c", "commit.gpgsign=false", *args], text=True).strip()

    git("init", "-q")
    (tmp_path / "scripts").mkdir()

    def commit(k, label):
        (tmp_path / "scripts" / "measure.py").write_text(f"limit = {k}\n")
        (tmp_path / "scripts" / "test_measure.py").write_text(f"def test_value(): assert {k}\n")
        git("add", "scripts")
        git("commit", "-qm", label)
        return git("rev-parse", "HEAD")

    commit(1, "Create")
    prior = commit(2, "A prior case")
    wanted = [commit(3, "Increase"), commit(4, "Another increase")]
    tip = commit(5, "Change authentication")
    monkeypatch.setitem(history.TIPS, "ozmaos", tip)
    cases, counts = history.inventory(tmp_path, "ozmaos", {prior})
    assert counts == dict(root_or_merge=1, eligible=2, previous_id=1, excluded_domain=1)
    assert [c["id"] for c in cases] == sorted(wanted, key=lambda v: history.sha((history.ORDER + v).encode()))
    files, tests, mode, root = history.load(tmp_path, cases[0])
    assert list(files) == ["scripts/measure.py"] and list(tests) == ["test_measure.py"]
    assert mode == "pytest" and root == "scripts"


def test_private_submissions_bind_each_condition_and_source(tmp_path):
    from evaluation.repository_coding.repair.fixtures import write
    from evaluation.repository_coding.transfer import sibling_runs as runs

    saved = tmp_path / "first.json"
    folder = saved.with_suffix(".private")
    folder.mkdir()
    row = dict(id="42" * 20, ticket_sha256="a" * 64, corpus_sha256="b" * 64, suite_sha256="c" * 64)
    response = {"status": "needs_clarification", "trials": 2}
    for mode in runs.CONDITIONS:
        file = folder / f"{row['id']}-{mode}.json"
        key = write(file, runs.record(row, mode, response))
        item = dict(answer_sha256=key, **runs.summary(response))
        assert runs.sealed(saved, item, row, mode) == response
        with pytest.raises(RuntimeError, match="mismatched"):
            runs.sealed(saved, item, {**row, "corpus_sha256": "e" * 64}, mode)
        with pytest.raises(RuntimeError, match="summary"):
            runs.sealed(saved, {**item, "trials": 1}, row, mode)
        file.write_bytes(file.read_bytes() + b"\n")
        with pytest.raises(RuntimeError, match="bytes"):
            runs.sealed(saved, item, row, mode)


@pytest.mark.parametrize("exc,status", [(TimeoutError("late"), "timeout"), (ValueError("bad"), "error")])
def test_execution_failures_remain_in_the_denominator(monkeypatch, exc, status):
    from evaluation.repository_coding.transfer import sibling_runs as runs

    def fail(*args, **kwargs):
        assert kwargs["timeout"] == 300 and kwargs["budget"] == 32
        raise exc

    monkeypatch.setattr(runs.coding, "_repair", fail)
    item = runs.attempt(None, "request", {}, None)
    assert item["status"] == status and runs.summary(item)["patch_sha256"] is None
