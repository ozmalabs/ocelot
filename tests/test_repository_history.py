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


def test_first_answers_remain_separate_from_record_replays():
    import json

    from evaluation.repository_coding.transfer import record_checks as checks, sibling_runs as runs

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/history"
    selection = root / "selection.json"
    rows = {r["id"]: r for r in runs.cases(selection)}
    first = json.loads((root / "first.json").read_bytes())
    grades = json.loads((root / "grade.json").read_bytes())
    replay = json.loads((root / "records.json").read_bytes())
    assert history.sha(selection.read_bytes()) == checks.SELECTION
    assert all(r["selection_sha256"] == checks.SELECTION for r in (first, grades, replay))
    assert history.sha((root / "first.json").read_bytes()) == grades["submission_sha256"]
    assert first["engine_sha256"] == grades["engine_sha256"]
    assert rows.keys() == first["entries"].keys() == grades["scores"].keys()
    assert len(rows) == 8 and sum(r["methods"] for r in rows.values()) == 283
    assert sum(r["failures"] for r in rows.values()) == 91
    for mode, found in [("subject", 4), ("files", 6)]:
        results = [g[mode] for g in grades["scores"].values()]
        assert all(r["status"] == "needs_clarification" and r["patch_sha256"] is None for r in results)
        assert sum(bool(r["rank"]) for r in results) == found
        assert sum(r["trials"] for r in results) == (217 if mode == "files" else 0)
    assert replay["inspected"] is True and replay["budget"] == first["budget"] == 32
    assert [r["id"] for r in replay["cases"]] == [k for k, v in rows.items() if v["project"] == "ozmaos"]
    for case in replay["cases"]:
        key = case["id"][:8]
        original = rows[case["id"]]
        assert int(case["runs"][0]["failed"]) == original["failures"]
        if key not in checks.CHANGES:
            assert key == "66e24f1a" and case["status"] == "needs_clarification"
            assert case["trials"] == 0 and case["patch_sha256"] is None
            continue
        assert case["trials"] == 2 and case["matches"]
        assert case["production_sha256"] == original["reference_sha256"]
        assert [r["phase"] for r in case["runs"]] == ["parent", "candidate", "confirmation"]
        assert all(r["passed"] == "46" and r["failed"] == "0" for r in case["runs"][1:])
        assert case["verification"]["fixed"] == original["failures"]
        assert case["verification"]["preserved"] == original["methods"] - original["failures"]
        assert case["verification"]["unseen"] == 0 and case["verification"]["all_passed"]
        assert len(case["proof"]["agreements"].split(",")) == 9
        field, previous = checks.CHANGES[key]
        assert case["proof"]["field"] == field
        extra = case["extra"]
        assert extra["test_sha256"] == history.sha(checks.REVIEW.format(field=field, previous=previous).encode())
        assert extra["previous_rejected"] and extra["previous_already_tested"] == (key == "ffebf8fd")
        assert extra["variations"]["all_passed"] and extra["variations"]["unseen"] == 5
        assert extra["variations"]["fixed"] == 1 and extra["variations"]["preserved"] == 4


def test_linked_field_report_keeps_the_question_and_hidden_checks_separate():
    import json

    from evaluation.repository_coding.transfer import linked_checks as links, record_checks, sibling_runs

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/history"
    row, = [r for r in sibling_runs.cases(root / "selection.json") if r["id"] == links.REVISION]
    report = json.loads((root / "links.json").read_bytes())
    assert report["selection_sha256"] == record_checks.SELECTION and report["id"] == row["id"]
    assert report["inspected"] is True and report["budget"] == 32
    assert report["first"] == dict(patch_sha256=None, status="needs_clarification", trials=0)
    assert report["question"]["uses"] == "6" and report["question"]["path"] == row["source"]
    assert report["question"]["detail"] == report["detail"] == links.DETAIL
    assert report["detail_bytes"] == len(links.DETAIL.encode()) == 54
    assert report["proof"]["rule"] == "positive_integer"
    assert report["proof"]["key"] == report["question"]["key"]
    assert report["proof"]["field"] == report["question"]["field"]
    assert report["answer"]["trials"] == 2 and report["answer"]["status"] == "proposed"
    assert report["matches"] and report["production_sha256"] == row["reference_sha256"]
    assert [int(item["passed"]) for item in report["runs"]] == [24, 58, 58]
    review = report["verification"]
    assert review["fixed"] == row["failures"] == 34 and review["preserved"] == 24
    assert review["all_passed"] and review["unseen"] == 0
    extra = report["extra"]
    assert extra["sha256"] == history.sha(links.REVIEW.encode())
    groups = extra["groups"]
    assert {k: v["fixed"] for k, v in groups.items()} == dict(valid=6, wrong=0, missing=2, changed=2, invalid=0)
    assert all(v["all_passed"] and v["fixed"] + v["preserved"] == v["unseen"] for v in groups.values())
    assert sum(v["unseen"] for v in groups.values()) == extra["methods"] == 31


def test_sdk_plan_sizes_history_variations_and_partial_plans():
    import json

    from evaluation.repository_coding.transfer import method_checks as methods, record_checks, sibling_runs

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/history"
    row, = [r for r in sibling_runs.cases(root / "selection.json") if r["id"] == methods.REVISION]
    before = json.loads((root / "method-before.json").read_bytes())
    report = json.loads((root / "methods.json").read_bytes())
    assert report["inspected"] is True and report["selection_sha256"] == record_checks.SELECTION
    assert before["status"] == "needs_clarification" and before["added_bytes"] == 1053
    assert all(report[k] == row[k] == before[k] for k in ("id", "parent", "corpus_sha256", "files"))
    assert report["ticket_bytes"] == 87 and report["ticket_sha256"] == row["ticket_sha256"]
    original = report["extraction"]["checks"]
    assert original["all_passed"] and original["preserved"] == 2
    for mode, plan in [("full", methods.PLAN), ("compact", methods.COMPACT)]:
        check = report[mode]
        text = methods.coding.plan_text(json.loads(plan.read_bytes())).encode()
        assert check["plan"] == plan.name and check["instruction_bytes"] == len(text)
        assert check["instruction_sha256"] == history.sha(text)
        assert check["production_sha256"] == row["reference_sha256"]
        assert check["repeat"] == "already_satisfied"
        assert check["proof"]["CodeMethodExtraction"]["worker"] == check["proof"]["CodeStateTransition"]["writer"]
        assert check["verification"]["all_passed"] and check["verification"]["fixed"] == 1
        assert check["verification"]["preserved"] == 1
        assert check["extra"]["test_sha256"] == history.sha(methods.REVIEW.encode())
        extra = check["extra"]["checks"]
        assert extra["all_passed"] and extra["unseen"] == len(check["extra"]["parent"]) == 9
        assert extra["fixed"] == 6 and extra["preserved"] == 3
    full, compact = report["full"], report["compact"]
    assert full["instruction_sha256"] == before["instruction_sha256"]
    assert compact["instruction_sha256"] == methods.COMPACT_SHA
    assert full["instruction_bytes"] == before["instruction_bytes"] == 1148
    assert compact["instruction_bytes"] == 575 and full["patch_sha256"] == compact["patch_sha256"]
    assert full["scheduled_bytes"] == 1148 and compact["scheduled_bytes"] == 592
    assert full["extra"] == compact["extra"] and full["verification"] == compact["verification"]
    assert compact["proof"]["CodeParallelIndex"]["index"] == compact["proof"]["CodeOrderedLookup"]["index"]
    assert compact["proof"]["CodeCallChoice"]["guard"] == "key"
    omissions = report["variants"]
    assert omissions["omit_stored_state"]["status"] == "needs_clarification"
    assert omissions["omit_transition"]["upstream_passed"] == 1
    assert len(omissions["omit_transition"]["failed"]) == 6
    for name, test in [("identity", "test_same_revisions_different_premise_contents"),
                       ("input_choice", "test_retirement_records_the_reason_once")]:
        variant = omissions["omit_" + name]
        assert variant["upstream_passed"] == 2
        assert variant["failed"] == ["test_histories.py::" + test]


def test_continuation_caps_familiar_changes_and_keeps_one_task_per_other_path(monkeypatch):
    from evaluation.repository_coding.transfer import next_files

    old = [{"source": "old.py"}]
    rows = [dict(source=source, id=str(i)) for i, source in enumerate([
        "old.py", "new.py", "new.py", "new.py", "old.py", "old.py", "old.py", "other.py", "more.py",
        "fourth.py", "extra.py",
    ])]

    def qualify(repo, row):
        return "unavailable" if row["id"] == "1" else row

    monkeypatch.setattr(history, "qualify", qualify)
    result = next_files.admit(None, rows, old)
    assert result["counts"] == {"same": 3, "other": 4}
    assert [r["id"] for r in result["cases"]] == ["0", "2", "4", "5", "7", "8", "9"]
    assert result["dispositions"] == {"duplicate_path": 1, "after_cap": 2, "unavailable": 1}
    assert len(rows) == len(result["cases"]) + sum(result["dispositions"].values())


def test_other_files_first_answers_remain_bound_to_the_frozen_selection():
    import json
    from collections import Counter

    from evaluation.repository_coding.transfer import next_files

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/other-files"
    selection, first = root / "selection.json", root / "first.json"
    rows = list(next_files.cases(selection))
    answers = json.loads(first.read_bytes())
    grades = json.loads((root / "grade.json").read_bytes())
    assert history.sha(selection.read_bytes()) == answers["selection_sha256"] == grades["selection_sha256"]
    assert history.sha(first.read_bytes()) == grades["submission_sha256"]
    assert answers["engine_sha256"] == grades["engine_sha256"]
    assert {r["id"] for r in rows} == answers["entries"].keys() == grades["scores"].keys()
    observed = Counter()
    for group, expected in [("same", (3, 80, 14, 3, 93)), ("other", (5, 88, 17, 3, 124))]:
        tasks = [r for r in rows if r["group"] == group]
        scores = [grades["scores"][r["id"]] for r in tasks]
        assert (len(tasks), sum(r["methods"] for r in tasks), sum(r["failures"] for r in tasks),
                sum(bool(g["subject"]["rank"]) for g in scores),
                sum(g["files"]["trials"] for g in scores)) == expected
        for task, score in zip(tasks, scores):
            entry = answers["entries"][task["id"]]
            assert entry.keys() == score.keys() == set(next_files.CONDITIONS)
            for mode, result in score.items():
                assert result["status"] == entry[mode]["status"] == "needs_clarification"
                assert result["patch_sha256"] is entry[mode]["patch_sha256"] is None
                assert result["trials"] == entry[mode]["trials"]
                if mode != "subject":
                    assert 1 <= result["rank"] <= 10
                if mode != "files":
                    assert not result["trials"]
            observed.update(score["files"]["observations"])
    assert observed == {"regressed": 150, "incomplete": 67, "baseline": 8}


def test_boundary_replays_measure_diagnostic_and_unreached_sites_separately():
    import json

    from evaluation.repository_coding.transfer import boundary_checks as checks, next_files

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/other-files"
    selection = root / "selection.json"
    tasks = {r["id"]: r for r in next_files.cases(selection)}
    report = json.loads((root / "boundaries.json").read_bytes())
    assert report["selection_sha256"] == checks.SELECTION == history.sha(selection.read_bytes())
    assert report["inspected"] and report["budget"] == 32
    assert [c["id"][:8] for c in report["cases"]] == [checks.ART, checks.MATCH]
    for case in report["cases"]:
        key = case["id"][:8]
        row = tasks[case["id"]]
        assert case["matches"] and case["production_sha256"] == row["reference_sha256"]
        assert case["subject"]["trials"] == 0 and case["files"]["trials"] == 2
        assert case["files"]["status"] == "proposed"
        assert case["verification"]["fixed"] == row["failures"] == 1
        assert case["verification"]["preserved"] == row["methods"] - 1
        assert case["verification"]["all_passed"]
        proof = case["proof"]
        assert [r["phase"] for r in proof["runs"]] == ["parent", "candidate", "confirmation"]
        assert [int(r["passed"]) for r in proof["runs"]] == [row["methods"] - 1] + [row["methods"]] * 2
        extra = case["extra"]
        assert extra["test_sha256"] == history.sha(checks.REVIEW[key].encode())
        assert extra["checks"]["all_passed"] and len(extra["parent"]) == extra["checks"]["unseen"]
        variants = case["variants"]
        if key == checks.ART:
            assert case["subject"]["status"] == "needs_clarification"
            assert proof["rows"]["widths"] == "47,46,46"
            assert proof["rows"]["symbol"] == "COMBINED_HEADER"
            assert proof["site"]["failing_checks"] == proof["site"]["failure_frames"] == "0"
            assert (extra["checks"]["fixed"], extra["checks"]["preserved"]) == (1, 5)
            omissions = {"pad_short_rows": "exact_fit", "trim_start": "keep_leading_indent"}
            missed = set(omissions)
        else:
            assert case["subject"]["status"] == "proposed"
            assert case["subject"]["patch_sha256"] == case["files"]["patch_sha256"]
            assert proof["group"]["family"] == "ID"
            assert [call["reached_by_failure"] for call in proof["calls"]] == ["yes", "yes", "yes", "no"]
            assert (extra["checks"]["fixed"], extra["checks"]["preserved"]) == (4, 4)
            omissions = {"omit_line_81": "slug_rejection", "omit_line_123": "node_rejection",
                         "omit_line_163": "verifier_rejection", "omit_line_526": "dispatch_rejection"}
            missed = {"omit_line_526"}
        assert omissions.keys() == variants.keys()
        for name, expected in omissions.items():
            assert variants[name]["failed"] == [f"{checks.EXTRA}::test_{expected}"]
            assert variants[name]["upstream_passed"] == row["methods"] - int(name not in missed)


def test_record_step_evidence_matches_all_subsets_and_first_results_stay_closed():
    import json

    from evaluation.repository_coding.transfer import next_files, step_checks as checks

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/other-files"
    selection = root / "selection.json"
    tasks = {r["id"]: r for r in next_files.cases(selection)}
    first = json.loads((root / "grade.json").read_bytes())
    report = json.loads((root / "steps.json").read_bytes())
    assert report["selection_sha256"] == first["selection_sha256"] == history.sha(selection.read_bytes())
    assert tasks.keys() == report["cases"].keys() == first["scores"].keys()
    assert report["inspected"] and report["budget"] == 32 and report["condition"] == "records"
    for task, result in report["cases"].items():
        old = first["scores"][task]["records"]
        assert old["status"] == "needs_clarification" and old["trials"] == 0 and not old["patch_sha256"]
        if not task.startswith(checks.FOCUS):
            assert result == {k: old[k] for k in ("status", "trials", "patch_sha256")}
    key, = [k for k in tasks if k.startswith(checks.FOCUS)]
    result = report["cases"][key]
    assert result["trials"] == 4 and result["status"] == "proposed"
    assert result["matches"] and result["production_sha256"] == tasks[key]["reference_sha256"]
    assert result["short"] == dict(trials=2, status="needs_clarification", patch_sha256=None)
    steps, runs = result["proof"]["steps"], result["proof"]["runs"]
    assert [s["rule"] for s in steps] == ["extend_set", "replace_pair", "extend_list"]
    assert [s["caller"] for s in steps] == ["33", "48", "225"]
    assert len({(s["example"], s["builder"]) for s in steps}) == 1
    assert [s["failures"] for s in steps] == [t["failed"] for t in runs[:3]]
    assert [r["status"] for r in runs] == ["baseline", "incomplete", "incomplete", "improved", "improved"]
    variants = result["variants"]
    assert [variants[str(i)]["passed"] for i in range(8)] == [1, 2, 1, 12, 1, 2, 1, 13]
    assert len({r["production_sha256"] for r in variants.values()}) == 8
    assert runs[0]["sha256"] == tasks[key]["corpus_sha256"]
    for run, index in zip(runs[1:], ("1", "3", "7", "7"), strict=True):
        assert run["sha256"] == variants[index]["production_sha256"]
        assert int(run["passed"]) == variants[index]["passed"]
    assert result["verification"]["fixed"] == 12 and result["verification"]["preserved"] == 1
    assert result["verification"]["all_passed"]
    extra = result["extra"]
    assert extra["test_sha256"] == history.sha(checks.REVIEW.encode())
    assert extra["checks"]["all_passed"] and extra["checks"]["unseen"] == 9
    assert extra["checks"]["fixed"] == 8 and extra["checks"]["preserved"] == 1


def test_three_help_surfaces_stay_distinct_from_the_first_unsolved_subject():
    import json

    from domains import repository_coding as coding
    from evaluation.repository_coding.transfer import boundary_checks, next_files, wording_checks as checks

    root = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/other-files"
    selection = root / "selection.json"
    task, = [r for r in next_files.cases(selection) if r["id"] == checks.REVISION]
    report = json.loads((root / "wording.json").read_bytes())
    assert report["inspected"] and report["id"] == task["id"] and report["parent"] == task["parent"]
    assert report["selection_sha256"] == history.sha(selection.read_bytes()) == boundary_checks.SELECTION
    assert report["plan_sha256"] == checks.PLAN_SHA == history.sha(checks.PLAN.read_bytes())
    assert report["files"] == task["files"] == 853
    assert report["production_sha256"] == task["reference_sha256"]
    assert report["ticket_sha256"] == task["ticket_sha256"]
    plan = json.loads(checks.PLAN.read_bytes())
    text = coding.plan_text(plan).encode()
    assert report["instruction_sha256"] == history.sha(text)
    assert report["instruction_bytes"] == len(text) == 425
    assert report["wording_bytes"] == 232 and report["added_bytes"] == 349
    assert report["repeat"] == "already_satisfied"
    assert report["verification"]["fixed"] == task["failures"] == 1
    assert report["verification"]["preserved"] == task["methods"] - 1 == 19
    assert report["verification"]["all_passed"] and report["extra"]["checks"]["all_passed"]
    assert report["extra"]["test_sha256"] == history.sha(checks.REVIEW.encode())
    assert report["extra"]["checks"]["fixed"] == 3 and report["extra"]["checks"]["preserved"] == 2
    assert report["omissions"].keys() == report["proof"].keys() == set(checks.ROUTES)
    for route, step in zip(checks.ROUTES, plan["steps"][1:], strict=True):
        entry = report["proof"][route]
        expected = history.sha(step.split('"')[1].encode())
        assert entry["before"]["value_sha256"] != entry["after"]["value_sha256"] == expected
        assert entry["after"]["status"] == "satisfied"
        assert int(entry["after"]["segments"]) == (1 if route == "listing" else 2)
        omitted = report["omissions"][route]
        assert omitted["upstream_passed"] == task["methods"] - (route == "standalone")
        assert omitted["failed_extra"] == [f"{checks.EXTRA}::test_{route}"]
        assert omitted["production_sha256"] != report["production_sha256"]


def test_comparing_signatures_keeps_the_enclosing_class_and_checks_the_whole_call_change():
    from collections import Counter
    from evaluation.repository_coding.prerequisite_checks import declaration, grade

    first = "class A:\n    def send(self):\n        return deliver(x)\n"
    both = first + first.replace("class A", "class B")
    header = both.replace("send(self)", "send(self, *, tag=None)", 1)
    trial = declaration(both, header)
    call = "deliver(x, tag=tag)"
    actual = header.replace("deliver(x)", call, 1)
    reference = both.replace("deliver(x)", call, 1)
    for changed, score in [(actual, 1), (header.replace("deliver(x)", call), 0)]:
        counts = Counter()
        grade(counts, [(*trial, changed)], dict(isolated=reference, complete=actual))
        assert counts["matching_parameters"] == 1
        assert counts["matching_both"] == counts["matching_call"] == counts["exact_file"] == score
    counts = Counter()
    grade(counts, [(*trial, actual)], dict(isolated=reference, complete=reference.replace(
        "class B:\n    def send(self)", "class B:\n    def send(self, *, tag=None)")))
    assert counts["matching_call"] == 1 and not counts["matching_parameters"] and not counts["matching_both"]


def test_generated_header_does_not_make_a_distinct_historical_change(tmp_path):
    from collections import Counter
    from evaluation.repository_coding.prerequisite_checks import compare_copies, digest, write

    cases, details = {}, {}
    for name, comment, extra in [("original", "", ""), ("mirror", "# generated\n", ""),
                                 ("later", "", "done()\n")]:
        parent, after = comment + "send(a)\n", comment + "send(a, tag=tag)\n"
        task = dict(working=parent, path=name + ".py", words="add tag")
        held = dict(isolated=after, complete=after + extra)
        write(tmp_path / (name + ".json"), task)
        write(tmp_path / (name + ".held"), held)
        cases[name] = dict(task=digest(task), reference=digest(held))
        details[name] = Counter(matching_both=int(not extra))
    report = compare_copies(tmp_path, dict(cases=cases), details)
    assert report == dict(distinct_triples=2, copies=[["original", "mirror"]], distinct_matching_both=1)
