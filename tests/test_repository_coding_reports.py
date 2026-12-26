"""Recompute the claims in the dated reports without any sibling checkout."""
from collections import Counter
import json
from pathlib import Path

from evaluation.repository_coding import synthesis

ROOT = Path(__file__).resolve().parents[1]


def report_path(name):
    return ROOT / "evaluation" / "reports" / f"ocelot_coding_{name}_20261226.json"


def report(name):
    return json.loads(report_path(name).read_bytes())


def check_transition(parent, amended, comparison):
    fixed, preserved = set(parent["failed"]), set(parent["passed"])
    assert fixed and fixed.isdisjoint(preserved)
    assert sorted(fixed | preserved) == sorted(amended["passed"])
    assert not amended["failed"]
    assert comparison["status"] == "improved"
    assert sorted(fixed) == sorted(comparison["fixed"])
    assert comparison["preserved"] == len(preserved)
    assert not comparison["regressed"] and not comparison["still_failing"]
    return len(fixed), len(preserved)


def test_single_file_replays_distinguish_changes_and_preservation():
    rows = report("ability")["cases"]
    assert len({row["repo"] for row in rows}) == 5
    assert len({row["commit"] for row in rows}) == 10
    assert sum(row["production_match"] for row in rows) == 6
    outcomes = Counter()
    counts = []
    for row in rows:
        assert row["idempotent"]
        assert row["file_match"] == (row["output_sha256"] == row["target_sha256"])
        assert row["original_sha256"] != row["output_sha256"]
        assert row["comparison"]["patch_sha256"] == row["patch_sha256"]
        counts.append(check_transition(row["control"], row["edited"], row["comparison"]))
        assert [w["omitted_instruction"] for w in row["withdrawals"]] == list(
            range(1, len(row["instructions"]) + 1))
        for control in row["withdrawals"]:
            outcomes[control["status"]] += 1
            if control["status"] == "distinguished":
                assert control["failed"] and set(control["failed"]) <= set(row["edited"]["passed"])
                assert len(control["failed"]) + control["passed_count"] == len(row["edited"]["passed"])
            else:
                assert control["reason"] and "failed" not in control
    assert tuple(map(sum, zip(*counts))) == (24, 59)
    assert outcomes == {"distinguished": 15, "unmeasured": 1}


def test_three_file_proposal_predates_stronger_instruction():
    row = report("office")
    assert row["first"]["sources"] == row["first_proposal"]
    parent, first = row["parent_control"], row["first"]
    assert len(row["withdrawals"]) == 3
    for trial in (first, row["explicit"]):
        assert parent["suite_sha256"] == trial["suite_sha256"]
        assert check_transition(parent, trial, trial["comparison"]) == (3, 2)
    failures = []
    for path, trial in row["withdrawals"].items():
        assert trial["sources"] == {**first["sources"], path: parent["sources"][path]}
        assert trial["suite_sha256"] == first["suite_sha256"]
        assert sorted(trial["failed"] + trial["passed"]) == sorted(first["passed"])
        failures.extend(trial["failed"])
    assert sorted(failures) == sorted(parent["failed"])


def test_synthesis_compares_identical_inputs_and_separates_test_split():
    paired = report("synthesis")
    before, after = paired["before"], paired["after"]
    assert synthesis.compare(before, after) == paired
    for name in before["fixtures"]:
        synthesis.fixture(ROOT, name)
        assert before["fixtures"][name] == synthesis.FIXTURES[name][1]
    splits = after["mbpp_splits"]
    assert sorted(t for ids in splits.values() for t in ids) == sorted(after["mbpp"])
    assert len(after["training_exemplars"]) == 90
    assert set(after["training_exemplars"]) <= set(splits["train"])
    for key, prior, current, total in (("program", 83, 91, 125), ("python", 46, 91, 125),
                                        ("mbpp_test", 87, 89, 257)):
        summary = paired["summary"][key]
        assert summary["preserved"] == summary["before"]["passed"] == prior
        assert summary["after"]["passed"] == current
        assert sum(summary["after"].values()) == total
        assert not summary["lost"]
    assert all((after["python"][key] == "passed") == (status == "passed")
               for key, status in after["program"].items())


def test_localization_compares_the_same_frozen_changes_without_target_paths():
    from evaluation.repository_coding import locate

    comparison = report("localization")
    rows = comparison["cases"]
    assert locate.summary(rows) == comparison["summary"] == {
        "subject_with_files": {"needs_clarification": 11},
        "named": {"reproduced": 11},
        "lexical": {"reproduced": 7, "tie_or_no_overlap": 3, "needs_clarification": 1},
        "declarations": {"reproduced": 10, "needs_clarification": 1},
    }
    previous = {row["commit"]: {row["path"]: row["output_sha256"]} for row in report("ability")["cases"]}
    office = report("office")
    previous[office["commit"]] = office["first_proposal"]
    assert sorted(previous) == sorted(row["commit"] for row in rows)
    for row in rows:
        assert 8 <= len(row["pool"]) <= 16
        assert row["expected"] == previous[row["commit"]]
        assert set(row["expected"]) < row["pool"].keys()
        for method in ("subject_with_files", "named", "lexical", "declarations"):
            sample = row[method]
            assert sample["reproduced"] == (sample.get("changed") == row["expected"])
            if sample["reproduced"]:
                assert sample["targets"] == row["named"]["targets"]
        if not row["declarations"]["reproduced"]:
            assert row["case"] == "sdk-workflow"
            assert "ambiguous source" in row["declarations"]["reason"]


def test_posthoc_order_checks_are_labeled_separately_from_the_125():
    paired = report("synthesis")
    for key, expected in [("la_13_first_item", 5), ("la_25_index_of_max", 0)]:
        old, new = (paired[phase]["synthetic_diagnostics"][key] for phase in ("before", "after"))
        assert old["probe"] == new["probe"]
        assert not old["probe_result"]["ok"]
        assert new["probe_result"]["ok"] and new["probe_result"]["got"] == expected
        assert paired["before"]["program"][key] == paired["after"]["program"][key] == "passed"


def test_followup_has_contiguous_windows_and_separate_partial_probes():
    followup = report("followup")
    rows = followup["subjects"]
    assert len({r["commit"] for r in rows}) == len(rows) == 25
    assert Counter(r["status"] for r in rows) == followup["summary"] == {
        "needs_clarification": 18, "no_supported_modified_source": 7,
    }
    for repo, (start, end) in followup["windows"].items():
        head = start
        for row in rows:
            if row["repo"] == repo:
                assert row["parent"] == head
                head = row["commit"]
                assert bool(row["inputs"]) == (row["status"] == "needs_clarification")
                assert not row["patch_sha256"]
        assert head == end
    assert len(followup["partial_probes"]) == 2
    for probe in followup["partial_probes"]:
        row, = (r for r in rows if r["commit"] == probe["commit"])
        assert probe["path"] in row["inputs"]
        assert probe["preserved_other_settings"] and probe["idempotent"]
        assert probe["output_sha256"] != row["inputs"][probe["path"]]
        assert len(probe["introduced"]) == 2 * len(probe["instructions"])


def test_later_ci_case_separates_first_proposal_and_explicit_acceptance():
    row = report("ci")
    cases = row["outcomes"]
    assert row["first_revision"] == "a1e22736"
    assert row["case"]["proposal_sha256"] == cases["first"]["sha256"]
    contract = set(cases["parent"]["failed"])
    assert len(contract) == 12 and not cases["parent"]["passed"]
    assert len(cases["first"]["passed"]) == 9
    assert set(cases["first"]["failed"]) == set(cases["without_guard"]["failed"]
                                                + cases["without_fixture"]["failed"])
    for sample in cases.values():
        assert sorted(sample["passed"] + sample["failed"]) == sorted(contract)
    assert not cases["explicit"]["failed"] and not cases["reference"]["failed"]
    assert cases["explicit"]["sha256"] != cases["reference"]["sha256"]
    assert set(cases["without_tests"]["passed"]) == set(cases["without_fixture"]["failed"])
    assert row["other_settings_preserved"]
    assert row["local_run"]["modules"] == [row["case"]["peer"], *row["case"]["tests"]]
    assert len(row["local_run"]["passed"]) == 13


def test_android_frozen_triggers_and_later_requirement_are_independent():
    row = report("android")
    trials = row["outcomes"]
    original, frozen = trials["parent"], trials["frozen_triggers"]
    assert len(original["passed"]) == 3 and len(original["failed"]) == 6
    assert len(frozen["passed"]) == 7
    assert frozen["failed"] == trials["without_marker"]["failed"]
    assert sorted(frozen["failed"] + trials["without_triggers"]["failed"]) == original["failed"]
    assert not trials["explicit"]["failed"]
    assert trials["explicit"]["passed"] == trials["reference"]["passed"]
    probe, = (p for p in report("followup")["partial_probes"] if p["commit"] == row["commit"])
    assert probe["output_sha256"] == frozen["sources"][probe["path"]]


def test_wider_regression_counts_keep_missing_inputs_and_changed_cases_separate():
    comparison = report("regressions")
    assert len(set(comparison["modules"])) == 19
    assert len(comparison["archive_inputs"]) == 11
    missing = comparison["clean"]["after"]["missing"]
    assert len(missing) == 7 and sum(missing.values()) == 62 + 22
    assert {Path(path).name for path in missing} <= comparison["archive_inputs"].keys()
    for condition in ("clean", "archived"):
        run = comparison[condition]
        transitions = Counter()
        for row in run["transitions"]:
            transitions[row["before"], row["after"]] += row["count"]
        assert Counter((r["before"] or "absent", r["after"] or "absent")
                       for r in run["changed"]) == {
            (a, b): n for (a, b), n in transitions.items() if a != b
        }
        for index, side in enumerate(("before", "after")):
            totals = Counter()
            for pair, count in transitions.items():
                if pair[index] != "absent":
                    totals[pair[index]] += count
            assert totals == run[side]["counts"]
            if condition == "archived":
                assert not run[side]["missing"] and not totals["error"]
        assert transitions["pass", "absent"] == 1
        assert transitions["absent", "pass"] == 6
        assert not any(a == "pass" and b not in ("pass", "absent") for a, b in transitions)
        assert len(set(run["failures"])) == run["after"]["counts"]["failure"]
        assert len(set(run["setup_errors"])) == run["after"]["counts"].get("error", 0)


def test_factory_and_direct_closes_are_distinguished_by_their_callers():
    evidence = report("lifetime")
    trials = evidence["outcomes"]
    case = evidence["case"]
    original, production, direct = (trials[k] for k in ("parent", "first", "direct_only"))
    path, tests = case["path"], case["tests"]
    assert original["sources"][path] == direct["sources"][path] == case["original_sha256"]
    assert production["sources"][path] == case["proposal_sha256"]
    assert production["sources"][tests] == original["sources"][tests]
    assert trials["both"]["sources"] == {path: case["proposal_sha256"], tests: direct["sources"][tests]}
    assert trials["both"]["sources"] != trials["reference"]["sources"]
    assert evidence["unchanged_callers"] == 20 and evidence["subject_status"] == "needs_clarification"
    assert len(original["existing"]) == 5 and len(original["failed"]) == 7
    for label, trial in trials.items():
        assert trial["existing"] == original["existing"]
        has_factory = label in {"first", "both", "reference"}
        has_direct = label in {"direct_only", "both", "reference"}
        assert trial["passed"] == (original["failed"] if has_factory else [])
        assert trial["failed"] == ([] if has_factory else original["failed"])
        assert trial["handles"] == {
            "production": {"opened": 611, "closed_once": 611 if has_factory else 0},
            "direct": {"opened": 5, "closed_once": 5 if has_direct else 0},
        }


def test_frozen_and_refined_rewrites_use_identical_targets_and_keep_abstentions():
    from evaluation.repository_coding import rewrite

    first, later = report("rewrite"), report("standalone")
    assert first["tips"] == later["tips"] == {
        name: end for name, (_, end) in report("followup")["windows"].items()
    }
    assert first["ast_grep"] == later["ast_grep"]
    assert first["instruction"] == later["instruction"] == rewrite.INSTRUCTION
    assert later["standalone_instruction"] == rewrite.STANDALONE
    for run in (first, later):
        assert run["summary"] == rewrite.summary(run["cases"])
        assert run["controls_summary"] == rewrite.summary(run["controls"])
        assert run["summary"]["files"] == 61 and run["summary"]["sites"] == 158
        assert len({(row["repo"], row["path"]) for row in run["cases"]}) == 61
        assert sum(row["sites"] > 0 for row in run["cases"]) == 60
        assert run["controls_summary"]["files"] == 5
        for group in ("cases", "controls"):
            for row in run[group]:
                for method, outcome in row.items():
                    if not isinstance(outcome, dict):
                        continue
                    key = "raw_target_sha256" if method == "raw_standalone" else "target_sha256"
                    assert outcome["exact"] == (outcome["sha256"] == row[key])
                    if outcome.get("response") == "needs_clarification":
                        assert outcome["status"] == "unchanged" and outcome["reason"]
    for group in ("cases", "controls"):
        for old, new in zip(first[group], later[group], strict=True):
            for key in ("path", "original_sha256", "input_sha256", "target_sha256", "sites",
                        "ast_grep", "ast_grep_guarded"):
                assert old[key] == new[key]
            assert new["standalone"]["exact"] and new["raw_standalone"]["syntax_match"]
            assert new["raw_standalone"]["exact"] or new["raw_standalone"]["import_position_only"]
    assert first["summary"]["ocelot"]["exact"] == 58
    assert later["summary"]["ocelot"]["exact"] == 59
    assert later["summary"]["ast_grep_guarded"]["syntax_match"] == 61
    assert later["summary"]["ast_grep_guarded"]["exact"] == 60
    assert later["summary"]["raw_standalone"]["exact"] == 24
    assert first["controls_summary"]["ast_grep"]["exact"] == 3
    assert later["controls_summary"]["ast_grep_guarded"]["exact"] == 5


def test_repository_discovery_replays_the_old_operations_with_no_path_hints():
    trial = report("discovery")
    earlier = {r["commit"]: r for r in report("localization")["cases"]}
    assert len(trial["cases"]) == len(earlier) == 11
    assert {r["commit"] for r in trial["cases"]} == earlier.keys()
    assert trial["summary"] == {"reproduced": 10, "needs_clarification": 1}
    for row in trial["cases"]:
        previous = earlier[row["commit"]]
        assert row["parent"] == previous["parent"]
        assert row["expected"] == previous["expected"]
        assert row["guidance"] == previous["instructions"]
        assert row["files"] > len(previous["pool"])
        assert not any(row["omitted"].values())
        outcome = row["outcome"]
        if row["case"] == "sdk-workflow":
            assert outcome["status"] == "needs_clarification"
            assert "ambiguous source" in outcome["reason"]
        else:
            assert outcome["idempotent"] and outcome["reproduced"]
            assert outcome["changed"] == previous["expected"]


def test_ticket_first_attempts_are_bound_to_the_frozen_inputs_and_costs():
    from evaluation.repository_coding.pilot.screen import EDITOR, PILOT, TIPS, seen
    from evaluation.repository_coding.run import digest

    contract = PILOT / "contracts.json"
    tasks = json.loads(contract.read_bytes())
    first = report("tickets")
    direct = json.loads((PILOT / "direct.json").read_bytes())
    checks = report("ticket_checks")
    hints = report("ticket_hints")
    assert first["editor"] == tasks["editor"] == hints["editor"] == EDITOR
    assert first["driver_sha256"] == digest((PILOT / "attempts.py").read_bytes())
    assert hints["guidance_sha256"] == digest((PILOT / "hints.json").read_bytes())
    assert checks["control_sha256"] == digest((PILOT / "direct.json").read_bytes())
    assert all(batch["contract_sha256"] == digest(contract.read_bytes())
               for batch in (first, direct, checks, hints))
    cases = tasks["cases"]
    assert Counter(t["repo"] for t in cases) == {k: 2 for k in TIPS}
    assert len({t["commit"] for t in cases} - seen()) == 10
    assert {k: v["tip"] for k, v in tasks["screen"].items()} == TIPS
    assert all(sum(v["counts"].values()) == v["screened"] for v in tasks["screen"].values())
    totals = Counter()
    for task, sample, response, verdict, hint in zip(
            cases, first["cases"], direct["cases"], checks["cases"], hints["cases"], strict=True):
        assert task["id"] == sample["id"] == response["id"] == verdict["id"] == hint["id"]
        assert sample["parent"] == task["parent"] == verdict["parent_commit"]
        assert verdict["reference_commit"] == task["commit"]
        assert sample["ticket_sha256"] == digest(task["ticket"].encode())
        assert set(hint["component"]) == set(task["paths"]) - set(sample["outside_input"])
        assert set(hint["component"]) <= set(sample["shortlist"])
        assert 1 <= len(sample["shortlist"]) <= 16 < sample["files"]
        for method in ("ocelot", "script", "ocelot_shortlist", "script_shortlist"):
            attempt = sample[method]
            assert attempt["status"] == "needs_clarification"
            assert attempt["reason"] and not attempt["patch"] and not attempt["changed"]
            assert attempt["native_calls"] == 1
            assert 0 <= attempt["elapsed_ms"] <= tasks["ceiling_seconds"] * 1000
            leads = attempt["leads"]
            totals[method] += leads[0] in task["paths"]
            totals[method + "_top10"] += bool(set(leads) & set(task["paths"]))
            if method.endswith("_shortlist"):
                assert set(leads) <= set(sample["shortlist"])
        assert all(hint[s + "_attempt"]["status"] == "needs_clarification"
                   for s in ("component", "declaration", "example"))
        if "partial" in hint:
            assert hint["partial"]["patch"] and hint["partial_comparison"]["status"] == "incomplete"
            assert not hint["partial_comparison"]["fixed"] and not hint["partial_comparison"]["regressed"]
            assert hint["partial_checks"]["suite_sha256"] == verdict["parent"]["suite_sha256"]
            totals["fragments"] += 1
        assert response["project_runs"] == 0 and 0 < response["elapsed_seconds"] <= 600
        assert response["patch_sha256"] == digest(response["patch"].encode())
        assert {c["path"]: c["after"] for c in response["changed"]} == verdict["direct"]["sources"]
        assert {c["path"]: c["before"] for c in response["changed"]} == verdict["parent"]["sources"]
        for label in ("direct", "reference"):
            assert verdict[label]["suite_sha256"] == verdict["parent"]["suite_sha256"]
            fixed, kept = check_transition(verdict["parent"], verdict[label],
                                           verdict[label + "_comparison"])
            totals[label + "_fixed"] += fixed
            totals[label + "_kept"] += kept
    assert (totals["ocelot"], totals["ocelot_top10"], totals["script"]) == (4, 9, 2)
    assert (totals["ocelot_shortlist"], totals["script_shortlist"]) == (8, 4)
    assert totals["fragments"] == 5
    for label in ("direct", "reference"):
        assert (totals[label + "_fixed"], totals[label + "_kept"]) == (31, 37)


def test_ticket_withdrawals_match_exact_diff_hunks_and_extra_observations():
    from evaluation.repository_coding.pilot.screen import PILOT
    from evaluation.repository_coding.pilot.withdraw import variants
    from evaluation.repository_coding.run import digest

    original = report("ticket_checks")
    controls = json.loads((PILOT / "direct.json").read_bytes())
    removed = report("ticket_withdrawals")
    checks = ROOT / "evaluation/reports/ocelot_coding_ticket_checks_20261226.json"
    assert removed["checks_sha256"] == report("ticket_hints")["checks_sha256"] == digest(checks.read_bytes())
    counts = Counter()
    undistinguished = set()
    for case, direct, trial in zip(original["cases"], controls["cases"], removed["cases"], strict=True):
        assert case["id"] == direct["id"] == trial["id"]
        for i, ((path, hunk, text), row) in enumerate(zip(
                variants(direct["patch"]), trial["withdrawals"], strict=True), 1):
            assert (row["omitted"], row["path"], row["hunk"]) == (i, path, hunk)
            assert row["patch_sha256"] == digest(text.encode())
            counts[row["status"]] += 1
            if "failed" in row:
                assert row["passed_count"] + len(row["failed"]) == len(case["direct"]["passed"])
                assert set(row["failed"]) <= set(case["direct"]["passed"])
                assert bool(row["failed"]) == (row["status"] == "distinguished")
                if not row["failed"]:
                    undistinguished.add((trial["id"], i))
    assert counts == {"distinguished": 44, "undistinguished": 8, "build_failed": 2,
                      "invalid_program": 1, "unmeasured_timeout": 2}
    extra = report("ticket_supplement")
    assert extra["source_sha256"] == digest((PILOT / "supplement.py").read_bytes())
    observations = extra["outcomes"]
    for name in ("parent", "direct", "reference"):
        assert observations[name]["sources"] == original["cases"][0][name]["sources"]
        assert observations[name]["cli"] == observations[name]["defer"] == (name != "parent")
    for i in (6, 9, 10):
        assert ("guest-budget", i) in undistinguished
        assert observations[f"without-{i}"]["cli"] == (i == 6)
        assert observations[f"without-{i}"]["defer"] == (i != 6)


def test_development_repair_preserves_the_frozen_tickets_and_all_patch_bytes():
    from evaluation.repository_coding.pilot import dependencies as links, development as dev
    from evaluation.repository_coding.run import digest

    older = report("development")
    linked = report("dependencies")
    assert older["editor"] == dev.EDITOR
    assert linked["editor"] == links.EDITOR
    assert linked["prior_sha256"] == digest(links.PRIOR.read_bytes())
    checks = report("ticket_checks")["cases"]
    tasks = report("tickets")["cases"]
    totals, initial, final = Counter(), Counter(), Counter()
    for batch, driver in [(older, dev), (linked, links)]:
        assert batch["driver_sha256"] == digest(Path(driver.__file__).read_bytes())
        assert batch["contract_sha256"] == digest(dev.CONTRACTS.read_bytes())
        assert batch["checks_sha256"] == digest(dev.BASE.read_bytes())
    for before, after, source, task in zip(older["cases"], linked["cases"], checks, tasks, strict=True):
        name = source["id"]
        assert before["id"] == after["id"] == task["id"] == name
        for row in (before, after):
            assert row["parent"] == task["parent"]
            assert row["ticket_only"]["corpus_sha256"] == task["corpus_sha256"]
            assert row["ticket_only"]["status"] == "needs_clarification"
            assert not row["ticket_only"]["changed"]
        if name not in dev.RENAMES:
            assert "supervised" not in before and "supervised" not in after
            continue
        totals["plans"] += 1
        original = (dev.PLANS / f"{name}.json").read_bytes()
        revised = (links.LINKED / f"{name}.json").read_bytes()
        assert links.count_links(original, revised) == after["links"]
        totals["links"] += after["links"]
        assert after["same_patch"] and before["supervised"]["patch"] == after["supervised"]["patch"]
        for row, definition, tally in [(before, original, initial), (after, revised, final)]:
            plan = json.loads(definition)
            assert row["plan_sha256"] == digest(definition)
            assert row["instruction_bytes"] == len(dev.coding.plan_text(plan).encode())
            assert row["lessons"] == len(plan["lessons"])
            assert row["editing_steps"] + 1 == len(plan["steps"])
            assert [w["omitted"] for w in row["withdrawals"]] == plan["steps"][1:]
            for w in row["withdrawals"]:
                if "failed" in w:
                    assert w["passed"] + len(w["failed"]) == len(row["supervised"]["checks"]["passed"])
                    tally["failed" if w["failed"] else "unobserved"] += 1
                else:
                    tally[w.get("observation", w["status"])] += 1
            for key in ("conflict", "drift"):
                assert row[key]["status"] == "needs_clarification"
                assert not row[key]["patch_sha256"] and not row[key]["changed"]
            for key in ("supervised", "renamed"):
                run = row[key]
                assert run["status"] == "proposed" and run["repeated"] == "already_satisfied"
                assert run["patch_sha256"] == digest(run["patch"].encode())
                assert run["changed"] == sorted(source["parent"]["sources"])
                assert run["corpus_sha256"] == before[key]["corpus_sha256"]
                assert run["checks"]["suite_sha256"] == source["parent"]["suite_sha256"]
                if key == "supervised":
                    assert run["corpus_sha256"] == task["corpus_sha256"]
                    fixed, kept = check_transition(source["parent"], run["checks"], run["comparison"])
                    if row is after:
                        totals.update(fixed=fixed, kept=kept)
                else:
                    assert run["parent"]["passed"] == source["parent"]["passed"]
                    assert run["parent"]["failed"] == source["parent"]["failed"]
                    if row is after:
                        check_transition(run["parent"], run["checks"], run["comparison"])
                    else:
                        totals[run["comparison"]["status"]] += 1
                        totals["regressions"] += len(run["comparison"]["regressed"])
    assert totals == Counter(plans=5, links=14, fixed=14, kept=23, improved=3, regressed=1,
                             incomplete=1, regressions=2)
    assert initial == Counter(failed=16, unobserved=1, timeout=2, invalid_program=2)
    assert final == Counter(failed=9, unobserved=1, timeout=1, needs_clarification=10)


def test_extra_sequence_gap_probe_covers_the_unobserved_step_separately():
    from evaluation.repository_coding.pilot import continuity
    from evaluation.repository_coding.run import digest

    extra = report("continuity")
    assert extra["driver_sha256"] == digest(Path(continuity.__file__).read_bytes())
    row, = [r for r in report("dependencies")["cases"] if r["id"] == extra["id"]]
    unseen, = [r for r in row["withdrawals"] if r.get("failed") == []]
    assert unseen["omitted"] == "Apply continuity in check_events."
    cases = extra["cases"]
    assert {c["clipped"] for c in cases.values()} == {"accepted"}
    assert {k for k, v in cases.items() if v["gap"] == "accepted"} == {"parent", "without_continuity"}
    assert {k for k, v in cases.items() if v["gap"] == "rejected"} == {"reference", "direct", "complete"}
    assert [cases["complete"]["source_sha256"]] == list(row["supervised"]["checks"]["sources"].values())
    controls, = [r for r in report("ticket_checks")["cases"] if r["id"] == extra["id"]]
    for key in ("parent", "reference", "direct"):
        assert [cases[key]["source_sha256"]] == list(controls[key]["sources"].values())


def test_historical_transfer_keeps_first_predictions_distinct_from_site_hints():
    from evaluation.repository_coding.pilot import choices, score_transfer, transfer
    from evaluation.repository_coding.run import digest

    sealed = report("transfer")
    scores = report("transfer_scores")
    hints = report("transfer_hints")
    for batch, driver in [(sealed, transfer), (scores, score_transfer), (hints, choices)]:
        assert batch["driver_sha256"] == digest(Path(driver.__file__).read_bytes())
    assert hints["sealed_sha256"] == scores["sealed_sha256"] == digest(choices.SEALED.read_bytes())
    assert sealed["editor"] == transfer.EDITOR and hints["editor"] == choices.EDITOR
    repos = sealed["repositories"]
    assert {k: v["tip"] for k, v in repos.items()} == transfer.TIPS
    counts = Counter()
    for repo in repos.values():
        counts.update(repo["counts"])
        assert len({t["commit"] for t in repo["trials"]}) == len(repo["trials"]) <= 5
    assert (counts["history"], counts["groups"], counts["admitted"]) == (3943, 148, 11)
    selected = [row for repo in repos.values() for row in repo["trials"]]
    assert len(selected) == 8 and not {t["commit"] for t in selected} & transfer.excluded()
    totals = Counter()
    for trial, score, hint in zip(selected, scores["trials"], hints["trials"], strict=True):
        assert trial["commit"] == score["commit"] == hint["commit"]
        assert trial["target"] == score["target"] == hint["target"]
        assert len({item["before_sha256"] for item in [*trial["examples"], trial["target"]]}) == 3
        assert score["excerpt_exact"] and trial["excerpt"]["prediction_sha256"] == score["expected_excerpt_sha256"]
        assert not score["whole_file_exact"] and trial["whole_file"]["status"] == "needs_clarification"
        assert hint["input_sha256"] == trial["whole_file"]["input_sha256"]
        assert hint["expected_sha256"] == score["expected_file_sha256"]
        for key in ("unscoped", "named", "selected", "reframed"):
            if key in hint and hint[key]["exact"]:
                totals[key] += 1
                assert hint[key]["output_sha256"] == hint["expected_sha256"]
                assert hint[key]["repeated"] == "already_satisfied"
        if "python_parent_error" in hint:
            assert "indentation" in hint["unscoped"]["reason"]
            totals["invalid_parent"] += 1
    assert totals == Counter(named=4, selected=6, reframed=1, invalid_parent=1)


def test_clean_replay_bound_each_checked_candidate_to_its_historical_trial():
    from evaluation.repository_coding.pilot import replay
    from evaluation.repository_coding.run import digest

    clean = report("replay")
    assert clean["driver_sha256"] == digest(Path(replay.__file__).read_bytes())
    assert clean["earlier"] == report("discovery")["summary"]
    assert clean["fresh_candidate_checks"] and clean["transfer_cases"] == 8
    totals = Counter()
    for fresh, old in zip(clean["cases"], report("dependencies")["cases"], strict=True):
        assert fresh["id"] == old["id"]
        assert fresh["ticket"] == old["ticket_only"]["status"]
        assert ("supervised" in old) == ("supervised" in fresh)
        if "supervised" not in old:
            continue
        for key in ("supervised", "renamed"):
            assert fresh[key]["patch_sha256"] == old[key]["patch_sha256"]
            assert fresh[key]["repeated"] == "already_satisfied"
            assert fresh[key]["suite_sha256"] == old[key]["checks"]["suite_sha256"]
            assert fresh[key]["passed"] == len(old[key]["checks"]["passed"])
            totals[key] += fresh[key]["passed"]
        assert fresh["drift"] == fresh["conflict"] == "needs_clarification"
    assert totals == Counter(supervised=37, renamed=37)
    reruns = report("validation")["reports"]
    assert set(reruns) == {"replay", "goals", "guard_repair", "remaining", "remaining_matrix", "reuse"}
    for name, run in reruns.items():
        assert run["reference_sha256"] == digest(report_path(name).read_bytes())


def test_retention_preserves_the_inputs_and_reuses_new_and_old_lessons():
    from evaluation.repository_coding.pilot import retention
    from evaluation.repository_coding.run import digest

    run = report("retention")
    assert run["driver_sha256"] == digest(Path(retention.__file__).read_bytes())
    assert run["evidence_sha256"] == digest(retention.EVIDENCE.read_bytes())
    assert run["declared_baseline_revision"] == retention.BASELINE
    before, after = run["before"], run["after"]
    assert before["engine_sha256"] != after["engine_sha256"]
    plans = [r for r in report("dependencies")["cases"] if "supervised" in r]
    assert run["from_old"] == run["from_new"] == [r["id"] for r in plans]
    assert before["lessons"] == after["lessons"] == sum(r["lessons"] for r in plans)
    assert before["consumed"] == after["consumed"] == after["identifiers"] == 26
    saved = before["identifiers"] - after["identifiers"]
    assert saved == before["nodes"] - after["nodes"] == before["edges"] - after["edges"] == 110
    assert before["added_checkpoint_bytes"] - after["added_checkpoint_bytes"] == 18161
    assert run["supplied"]["full_bytes"] == sum(r["instruction_bytes"] for r in plans)
    assert run["supplied"]["steps_bytes"] == sum(
        len("\n".join(json.loads((retention.LINKED / (r["id"] + ".json")).read_bytes())["steps"]).encode())
        for r in plans
    )
    assert run["supplied"]["added_source_bytes"] == sum(
        len(line.encode()) - 1 for r in plans for line in r["supervised"]["patch"].splitlines(keepends=True)
        if line.startswith("+") and not line.startswith("+++ ")
    )
    repeated = report("retention_replay")
    validation = report("validation")
    assert repeated["current_revision"] == validation["revision"]
    assert repeated["after"]["engine_sha256"] == validation["debug_editor_sha256"]
    assert validation["retention_replay_sha256"] == digest(report_path("retention_replay").read_bytes())
    assert repeated["after"]["engine_sha256"] != after["engine_sha256"]
    assert repeated == {
        **run,
        "current_revision": repeated["current_revision"],
        "after": {
            **after,
            "engine_sha256": repeated["after"]["engine_sha256"],
            "added_checkpoint_bytes": after["added_checkpoint_bytes"] + 520,
        },
    }


def test_derived_goals_keep_failures_and_match_the_executed_source_bytes():
    from evaluation.repository_coding.pilot import goals
    from evaluation.repository_coding.run import digest

    first, second = report("goals_first"), report("goals")
    assert first["engine_sha256"] != second["engine_sha256"]
    for batch in (first, second):
        assert batch["driver_sha256"] == digest(Path(goals.__file__).read_bytes())
        assert batch["requests_sha256"] == digest(goals.GOALS.read_bytes())
        assert batch["evidence_sha256"] == digest(goals.EVIDENCE.read_bytes())
    requests = json.loads(goals.GOALS.read_bytes())
    totals = Counter()
    linked = [r for r in report("dependencies")["cases"] if "supervised" in r]
    for before, after, recorded in zip(first["cases"], second["cases"], linked, strict=True):
        name = recorded["id"]
        assert name == before["id"] == after["id"]
        plan = json.loads((goals.LINKED / f"{name}.json").read_bytes())
        plan["steps"] = requests[name]
        for row in [before, after]:
            assert row["steps_bytes"] == len("\n".join(plan["steps"]).encode())
            assert row["instruction_bytes"] == len(goals.coding.plan_text(plan).encode())
            assert row["collision"] == row["drift"] == "needs_clarification"
            assert row["withheld"] == {key: "needs_clarification" for key, _ in goals.omissions(plan)}
        primary = after["supervised"]
        totals.update(steps=after["steps_bytes"], full=after["instruction_bytes"],
                      requested=primary["requested"], goals=primary["goals"], planned=len(primary["order"]),
                      dependencies=primary["dependencies"], omissions=len(after["withheld"]))
        assert len(primary["order"]) == recorded["editing_steps"]
        assert primary["order"] == after["renamed"]["order"]
        for tag in ["supervised", "renamed"]:
            old, new = before[tag], after[tag]
            assert old["reverse_same"] and new["reverse_same"]
            assert new["exact"] and new["repeated"] == "already_satisfied"
            assert new["patch_sha256"] == recorded[tag]["patch_sha256"]
            assert [new["after"]] == list(recorded[tag]["checks"]["sources"].values())
            if name == "interrupted-verification":
                assert old["status"] == "needs_clarification" and not old["exact"]
                assert "changed the captured operands" in old["reason"]
                assert new["order"] == old["order"][:1] + old["order"][2:] + old["order"][1:2]
                assert old["retries"] == 0 and new["retries"] == 1
            else:
                assert old == new and new["retries"] == 0
    assert totals == Counter(steps=569, full=8090, requested=11, goals=7, planned=21, dependencies=12, omissions=10)


def test_subsequent_subjects_count_only_eligible_modified_targets():
    from evaluation.repository_coding.pilot import arrivals
    from evaluation.repository_coding.run import digest

    sealed, scored = report("arrivals"), report("arrivals_locations")
    assert scored["driver_sha256"] == sealed["driver_sha256"] == digest(Path(arrivals.__file__).read_bytes())
    assert scored["sealed_sha256"] == digest(arrivals.SEALED.read_bytes())
    assert Counter(r["repo"] for r in sealed["cases"]) == {"ozma-sdk": 14, "ozma": 5}
    assert len({r["commit"] for r in sealed["cases"]}) == 19
    for answer, score in zip(sealed["cases"], scored["cases"], strict=True):
        assert answer["commit"] == score["commit"]
        assert not answer["patch"] and answer["status"] == "needs_clarification"
        assert len(answer["leads"]) <= 10
        assert score["implementation"]["modified"] == [
            p for p in score["eligible"]["modified"] if not arrivals.is_test(p)]
        for field in ["eligible", "implementation"]:
            row = score[field]
            assert row["overlap"] == (answer["overlap"] in row["modified"])
            assert row["rank"] == next((i for i, p in enumerate(answer["leads"], 1)
                                        if p in row["modified"]), None)
    for field, counts in [("eligible", (13, 6, 10, 5)), ("implementation", (12, 6, 9, 5))]:
        rows = [r[field] for r in scored["cases"] if r[field]["modified"]]
        assert (len(rows), sum(r["rank"] == 1 for r in rows),
                sum(r["rank"] is not None for r in rows), sum(r["overlap"] for r in rows)) == counts


def test_first_arrival_proposals_keep_scope_and_failures_before_the_repair():
    from evaluation.repository_coding.pilot import arrival_checks as a, arrival_probes, guard_repair
    from evaluation.repository_coding.run import digest

    parents, plans, checks, probes = (report("arrivals_" + n) for n in ("parents", "plans", "checks", "probes"))
    for run in (parents, plans, checks):
        assert run["subjects_sha256"] == digest(a.SEALED.read_bytes())
        assert run["driver_sha256"] == digest(Path(a.__file__).read_bytes())
        assert run["engine_sha256"] == report("arrivals")["engine_sha256"]
    assert checks["sealed_sha256"] == probes["plans_sha256"] == digest(arrival_probes.PLANS.read_bytes())
    assert probes["driver_sha256"] == digest(Path(arrival_probes.__file__).read_bytes())
    repaired = report("guard_repair")
    assert repaired["inputs"][str(guard_repair.CHECKS.relative_to(ROOT))] == digest(guard_repair.CHECKS.read_bytes())
    for p, sha in repaired["inputs"].items():
        assert digest((ROOT / p).read_bytes()) == sha
    assert repaired["engine_sha256"] != checks["engine_sha256"]
    counts = {"cache-traffic": (15, 15), "playback-lifecycle": (1, 8)}
    for spec, baseline, prediction, run, retry in zip(
            a.CASES, parents["cases"], plans["cases"], checks["cases"], repaired["cases"], strict=True):
        case = a.task(spec)
        assert case == baseline["contract"] == prediction["contract"] == run["contract"]
        name, path = case["id"], case["path"]
        assert (retry["id"], retry["source"], retry["parent"], retry["reference"]) == (
            name, path, case["parent"], case["commit"])
        parent = run["parent"]
        assert parent == baseline["parent"]
        first, = prediction["attempts"]
        trial, = run["trials"]
        assert trial["plan"] == first["plan"]
        assert retry["first_sha256"] == first["after"] == probes[name]["sources"]["candidate"]
        assert probes[name]["sources"]["historical"] == run["reference"]["sources"][path]
        assert check_transition(parent, run["reference"], run["reference_comparison"]) == counts[name]
        for row, proposal, plan, scored in (
            (first, first, a.HERE / "arrivals" / first["plan"], trial),
            (retry, retry["proposal"], a.HERE / retry["plan"], retry),
        ):
            assert row["plan_sha256"] == digest(plan.read_bytes())
            assert row["instruction_bytes"] == len(a.coding.plan_text(json.loads(plan.read_bytes())).encode())
            assert proposal["status"] == "proposed" and row["repeated"] == "already_satisfied"
            assert proposal["corpus_sha256"] == case["corpus_sha256"]
            assert proposal["changed"] == [path]
            assert digest(row["patch"].encode()) == proposal["patch_sha256"]
            assert scored["checks"]["sources"] == {path: row["after"]}
            assert scored["checks"]["suite_sha256"] == parent["suite_sha256"] == run["reference"]["suite_sha256"]
            assert check_transition(parent, scored["checks"], scored["comparison"]) == counts[name]
    assert [row["attempts"][0]["instruction_bytes"] for row in plans["cases"]] == [1456, 3487]
    assert [row["instruction_bytes"] for row in repaired["cases"]] == [1456, 4509]
    before, after = probes["cache-traffic"], repaired["cases"][0]["traffic"]
    assert after == {**before["candidate"], "changed_blank_lines": 1}
    assert before["candidate"] == before["historical"]
    assert after["snapshots"] == 500 and after["mismatches"] == 0


def test_playback_discrepancies_and_repair_are_distinct_from_supervised_labels():
    from evaluation.repository_coding.pilot import guard_repair as g
    from evaluation.repository_coding.run import digest

    first = report("arrivals_probes")["playback-lifecycle"]
    repaired = report("guard_repair")["cases"][1]
    plan = json.loads(g.REPAIR.read_bytes())
    guards = plan["lessons"]["validate"]["guards"]
    rules = {r["name"]: r for r in repaired["rules"]}
    assert rules.keys() == guards.keys() and len(rules) == 4
    for name, spec in guards.items():
        rule = rules[name]
        assert (int(rule["examples"]), int(rule["checks"])) == (len(spec["examples"]), len(spec["checks"]))
        assert rule["surviving"] == "1" and rule["expression"] in repaired["patch"]
    observations = repaired["ablations"]
    assert json.loads(observations["question"]["arguments"]) == [800, 650]
    assert guards["advanced"]["examples"][-1] == observations["reference_answer"] == [800, 650, 1]
    assert observations["flipped_check"]["group"] == "checks"
    assert observations["flipped_check"]["expression"] == rules["advanced"]["expression"]
    singles = dict(g.probes.transcripts())
    control = singles.pop("control")
    samples = {"single": singles, "joint": dict(g.joint.transcripts())}
    for group in ("examples", "checks"):
        samples[group] = {f"{group}.{name}.{i}": g.expand(name, row[:-1])
                          for name, spec in guards.items() for i, row in enumerate(spec[group])}
    assert len({control} | {raw for group in samples.values() for raw in group.values()}) == 1590
    expected = {"single": (1042, 421, 7, 19), "joint": (512, 66, 3, 48),
                "examples": (26, 13, 1, 7), "checks": (9, 4, 0, 2)}
    for group, data in repaired["variations"].items():
        assert data["inputs_sha256"] == digest(b"".join(samples[group].values()))
        assert data["count"] == len(samples[group])
        hashes = data["verdicts_sha256"]
        assert hashes["first"] != hashes["repaired"] == hashes["historical"]
        assert not any(data["repaired"].values())
        a, b = data["first"]["accepted_only_here"], data["first"]["accepted_only_by_reference"]
        assert set(a).isdisjoint(b) and set(a + b) <= samples[group].keys()
        assert (data["count"], data["accepted_by_reference"], len(a), len(b)) == expected[group]
        if group == "single":
            assert first["only_accept"] == {**dict.fromkeys(a, "candidate"), **dict.fromkeys(b, "historical")}
            assert first["both_accept"] + len(b) == data["accepted_by_reference"]
            assert first["mutations"] == data["count"] == first["both_accept"] + first["both_reject"] + len(a + b)
            assert Counter(key.split("[")[0] for key in a + b) == {"pause": 2, "restore": 23, "resumed": 1}
    assert set(repaired["variations"]) == samples.keys()
    assert repaired["variations"]["joint"]["inputs_sha256"] == g.JOINT


def test_remaining_contracts_keep_the_initial_attempts_and_isolate_changes_in_instruction():
    import re

    from evaluation.repository_coding.pilot import remaining_matrix as m
    from evaluation.repository_coding.run import digest

    first, checked, matrix = map(report, ["remaining_first", "remaining", "remaining_matrix"])
    assert matrix["first_sha256"] == digest(m.FIRST.read_bytes())
    assert matrix["checked_sha256"] == digest(m.CHECKED.read_bytes())
    assert matrix["driver_sha256"] == digest(Path(m.__file__).read_bytes())
    assert matrix["current_sha256"] == checked["engine_sha256"]
    assert not first["executed"] and checked["executed"]
    assert first["inputs"] == checked["inputs"]
    for name, sha in checked["inputs"].items():
        assert digest((ROOT / name).read_bytes()) == sha
    assert first["editor_inputs_sha256"] != checked["editor_inputs_sha256"]
    previous = {row["id"]: row for row in report("ticket_checks")["cases"]}
    linked = {row["id"] for row in report("dependencies")["cases"] if "supervised" in row}
    assert previous.keys() - linked == m.remaining.RENAMES.keys() == m.remaining.DRIFT.keys()
    wins = {
        "baseline_initial": {"traversal-summary"},
        "baseline_revised": {"traversal-summary", "edition-picker"},
        "current_initial": {"traversal-summary", "document-deltas"},
        "current_revised": set(m.remaining.RENAMES),
    }
    totals = Counter()
    for start, row, cross in zip(first["cases"], checked["cases"], matrix["cases"], strict=True):
        name, path = row["id"], row["path"]
        assert start["id"] == cross["id"] == name
        assert start["path"] == path and start["parent"] == row["parent"] == previous[name]["parent_commit"]
        initial = previous[name]["parent"]
        assert row["supervised"]["parent"]["sources"] == initial["sources"]
        assert cross["plan_changed"] == (start["plan_sha256"] != row["plan_sha256"])
        assert cross["plan_changed"] == (name not in {"document-deltas", "traversal-summary"})
        file = m.remaining.PLANS / f"{name}.json"
        plan = json.loads(file.read_bytes())
        assert row["plan_sha256"] == digest(file.read_bytes())
        assert row["lessons"] == len(plan["lessons"])
        assert row["instruction_bytes"] == len(m.coding.plan_text(plan).encode())
        for key in ("conflict", "drift"):
            for trial in (start[key], row[key]):
                assert trial["status"] == "needs_clarification"
                assert not trial["changed"] and trial["patch_sha256"] is None
        assert "ambiguous source" in row["conflict"]["reason"]
        assert "no matching" in row["drift"]["reason"]
        for tag in ("supervised", "renamed"):
            result = row[tag]
            assert start[tag]["corpus_sha256"] == result["corpus_sha256"]
            assert result["status"] == "proposed" and result["repeated"] == "already_satisfied"
            assert result["patch_sha256"] == digest(result["patch"].encode())
            assert result["after"] == result["checks"]["sources"][path] == cross[tag + "_sha256"]
            assert result["changed"] == [path]
            assert result["checks"]["sources"] == {**initial["sources"], path: result["after"]}
            for key in ("passed", "failed", "suite_sha256"):
                assert result["parent"][key] == initial[key]
            assert result["checks"]["suite_sha256"] == initial["suite_sha256"]
            fixed, kept = check_transition(result["parent"], result["checks"], result["comparison"])
            assert cross[tag].keys() == wins.keys()
            for label, accepted in wins.items():
                sample = cross[tag][label]
                assert sample["exact"] == (name in accepted)
                assert sample["status"] == ("proposed" if sample["exact"] else "needs_clarification")
                assert sample["patch_sha256"] == (result["patch_sha256"] if sample["exact"] else None)
            for key in ("status", "reason", "patch_sha256"):
                assert cross[tag]["baseline_initial"][key] == start[tag][key]
        pattern, replacement, _ = m.remaining.RENAMES[name]
        diff = row["supervised"]["patch"]
        assert re.sub(pattern, replacement, diff) == row["renamed"]["patch"] != diff
        totals.update(fixed=fixed, kept=kept, lessons=row["lessons"], steps=len(row["supervised"]["schedule"]["order"]),
                      first=start["instruction_bytes"], supplied=row["instruction_bytes"],
                      repeat=len("\n".join(plan["steps"]).encode()),
                      added=sum(len(line.encode()) - 1 for line in diff.splitlines(keepends=True)
                                if line.startswith("+") and not line.startswith("+++ ")))
    assert totals == Counter(fixed=17, kept=14, lessons=37, steps=38, first=26435, supplied=27195,
                             repeat=1299, added=13752)


def test_repeat_request_uses_the_same_ten_plans_sources_and_observations():
    from evaluation.repository_coding.pilot import reuse
    from evaluation.repository_coding.run import digest

    data = report("reuse")
    for file, sha in data["inputs"].items():
        # Keep runtime hashes as historical evidence. Changes to unrelated
        # world features must not rewrite the original checkpoint experiment.
        if file.startswith("evaluation/"):
            assert digest((ROOT / file).read_bytes()) == sha
    linked = {r["id"]: r for r in report("dependencies")["cases"] if "supervised" in r}
    additional = {r["id"]: r for r in report("remaining")["cases"]}
    by_name = {**linked, **additional}
    steps = json.loads(reuse.goals.GOALS.read_bytes())
    assert len(data["cases"]) == len(by_name) == 10
    assert data["cases"].keys() == by_name.keys()
    totals = Counter()
    for name, row in data["cases"].items():
        recorded = by_name[name]
        plans = reuse.goals.LINKED if name in linked else reuse.remaining.PLANS
        plan = json.loads((plans / f"{name}.json").read_bytes())
        if name in linked:
            plan["steps"] = steps[name]
        text = reuse.coding.plan_text(plan).encode()
        assert row["plan_sha256"] == digest(text)
        assert row["instruction_bytes"] == len(text)
        assert row["steps_bytes"] == len("\n".join(plan["steps"]).encode())
        assert row["lessons"] == len(plan["lessons"])
        assert row["drift"] == "needs_clarification"
        assert row["patches"] == dict.fromkeys(["lessons", "request"], recorded["renamed"]["patch_sha256"])
        for variant in ("supervised", "renamed"):
            comparison = recorded[variant]["comparison"]
            assert row["fixed"] == len(comparison["fixed"])
            assert row["preserved"] == comparison["preserved"]
        totals.update({k: row[k] for k in ("instruction_bytes", "steps_bytes", "lessons", "fixed", "preserved")})
    assert totals == Counter(instruction_bytes=35285, steps_bytes=1868, lessons=55, fixed=31, preserved=37)
    assert data["taught_growth"] == 349215
    assert data["repeated_growth"] == {"lessons": 275092, "request": 273300}


def utilisation_report(name):
    return json.loads((ROOT / "evaluation" / "ocelot_utilisation" / f"{name}.json").read_bytes())


def test_collection_witnesses_split_off_examples_that_only_look_correct():
    import hashlib
    from evaluation.repository_coding import collection_witnesses

    paired = utilisation_report("synthesis")
    assert synthesis.compare(paired["before"], paired["after"]) == paired
    for group in ("program", "python", "mbpp_test"):
        assert not paired["summary"][group]["lost"]
    assert paired["summary"]["mbpp_test"]["gained"] == ["409"]
    checks = utilisation_report("collection_witnesses")
    assert checks["before"]["evaluator_sha256"] == checks["after"]["evaluator_sha256"]
    for stage, record in checks.items():
        battery = paired[stage]
        assert record["fixture_sha256"] == battery["fixtures"]["mbpp"]
        assert record["helper_sha256"] == battery["evaluator_sha256"]
        assert record["revision"] == battery["revision"]
        assert record["engine_source"] == battery["engine_source"]
        for task_id, row in record["tasks"].items():
            probes = list(collection_witnesses.witnesses(int(task_id), "a"))
            assert len(probes) == row["witnesses"]
            assert row["witness_sha256"] == hashlib.sha256(
                json.dumps(probes, sort_keys=True).encode()).hexdigest()
            assert row["held_out_passed"] == (battery["mbpp"][task_id] == "passed")
            if stage == "before":
                assert row["first_disagreement"] and row["native_passes"] < len(probes)
                assert row["python_all"] == "disagrees"
            else:
                assert row["first_disagreement"] is None
                assert row["native_passes"] == len(probes) and row["python_all"] == "passed"
    assert sum(r["witnesses"] for r in checks["after"]["tasks"].values()) == 2031


def test_restored_searches_distinguish_proposals_from_checked_changes():
    import hashlib

    earlier = utilisation_report("repository_search")
    later = utilisation_report("later_changes")
    for record in (earlier, later):
        assert not record["tracked_changes"]
        assert hashlib.sha256((ROOT / record["baseline"]).read_bytes()).hexdigest() == (
            record["baseline_sha256"])
    assert earlier["revision"] == later["revision"]
    assert len(earlier["cases"]) == 11
    assert sum(c["subject"]["target_in_leads"] for c in earlier["cases"]) == 9
    assert sum(c["guided"]["reproduced"] for c in earlier["cases"]) == 10
    assert sum(c["answers_restored"] for c in earlier["cases"]) == 12
    for row in earlier["cases"]:
        assert row["subject"]["status"] == "needs_clarification"
        assert row.get("scoped", row["guided"])["reproduced"]
        assert row["history_restored"] and row["replayed_and_idempotent"]

    first = utilisation_report("transfer_baseline")
    assert len(first["cases"]) == len(later["cases"]) == 2
    for original, row in zip(first["cases"], later["cases"]):
        for key in ("repo", "commit", "target", "corpus_sha256", "source_count"):
            assert original[key] == row[key]
        assert original["guided"]["proposed_edits"] == original["subject"]["proposed_edits"] == 0
        assert row["subject"] == "needs_clarification" and row["guided"] == "proposed"
        assert row["answer_restored"] and row["restored"] and row["idempotent"]
        assert row["duplicate_target"] == "needs_clarification"
        checks = row["checks"]
        assert checks["parent"]["failed"] == row["fixed"]
        assert len(checks["parent"]["passed"]) == row["preserved"]
        assert not checks["candidate"]["failed"]
        assert sorted(checks["candidate"]["passed"]) == sorted(
            checks["parent"]["passed"] + row["fixed"])
        assert set(checks["candidate"]["passed"]) == set(checks["reference"]["passed"])


def test_status_repair_checks_both_ends_and_rejects_stale_evidence():
    trials = utilisation_report("status_repair")["trials"]
    assert {trial["first_missing_at"] for trial in trials} == {"sender", "renderer"}
    for trial in trials:
        assert trial["exact"] and trial["idempotent"] and trial["replayed"]
        assert trial["refused_stale"] and trial["assessment"] == "improved"
        assert trial["parent"]["failed"] == trial["candidate"]["passed"]
        assert not trial["candidate"]["failed"]
        assert {row["status"] for row in trial["after"]} == {403, 404, 503}
