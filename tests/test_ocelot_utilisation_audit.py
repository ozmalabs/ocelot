"""Exercise the inventory on isolated, deliberately incomplete source trees."""

import subprocess

import pytest

from scripts import audit_ocelot_utilisation as audit


def _track(tmp_path, sources):
    for name, text in sources.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "--all"], cwd=tmp_path, check=True)


def test_reachability_is_structural_and_tracks_overlapping_consumers(tmp_path):
    _track(tmp_path, {
        "scripts/ocelot_api.py": "import domains.sub.entry\nraise RuntimeError('never execute')",
        "domains/__init__.py": "from . import common",
        "domains/common.py": "",
        "domains/sub/__init__.py": "",
        "domains/sub/entry.py": "from .. import service\nimportlib.import_module('.lazy', __package__)",
        "domains/sub/lazy.py": "import domains.sub.entry",
        "domains/service.py": "",
        "domains/manual.py": "if __name__ == '__main__': run()",
        "domains/probe.py": "import domains.service",
        "domains/orphan.py": "",
        "build/example": "generated output",
        "tests/test_x.py": "from domains import probe",
        "tests/fixtures/invalid.py": "!",
        "deploy/serve.service": "[Service]\nExecStart=/usr/bin/python -m domains.service",
        "deploy/serve.timer": "[Timer]",
    })
    (tmp_path / "domains/untracked.py").write_text("!")
    details = {}
    report = audit.inventory(tmp_path, details=details)
    py = report["python"]
    assert len(details) == sum(report["roles"].values()) == report["tracked_files"]
    assert details["build/example"]["role"] == "build_output"
    assert not py["parse_errors"] and py["archive_fixture_or_draft"] == 1
    assert not report["deployment"]["unresolved"]
    assert py["possible_paths_overlap"]["agent_and_api"] == 6
    assert py["test_only"] == ["domains/probe.py"]
    assert py["no_static_path"] == ["domains/orphan.py"]
    assert details["domains/manual.py"]["possible_from"] == ["standalone"]
    assert {"agent_and_api", "service_entry", "verification"} <= set(
        details["domains/service.py"]["possible_from"])
    assert "domains/sub/lazy.py" in details["domains/sub/entry.py"]["imports"]


def test_missing_entry_service_and_broken_or_missing_replacement_are_reported(tmp_path):
    old, replacement = next(iter(audit.SUPERSEDED.items()))
    _track(tmp_path, {
        old: "if True:\n",
        "deploy/missing.timer": "[Timer]\nUnit=nothing.service",
        "deploy/broken.service": "ExecStart=/opt/ocelot/scripts/broken.py",
        "scripts/other.py": "if True:\n",
    })
    report = audit.inventory(tmp_path)
    assert report["deployment"]["unresolved"] == ["deploy/broken.service", "deploy/missing.timer"]
    py = report["python"]
    assert sorted(py["missing_agent_entries"]) == sorted(audit.ENTRIES)
    assert py["superseded_analyzers"][old]["parse_error"] == ["IndentationError", 1]
    assert {p for p, _, _ in py["parse_errors"]} == {replacement, "scripts/other.py"}
    _track(tmp_path, {replacement: "!"})
    assert [replacement, "SyntaxError", 1] in audit.inventory(tmp_path)["python"]["parse_errors"]


def test_identifies_checkout_literals_in_transitive_service_and_agent_helpers(tmp_path):
    path = "'/tmp/old/internal/research/experiments/gamma-substrate'"
    _track(tmp_path, {
        "scripts/ocelot_api.py": "from scripts import helper",
        "scripts/helper.py": f"ROOT = {path}",
        "scripts/optional.py": f"ROOT = {path}",
        "scripts/service.py": "import scripts.helper",
        "deploy/demo.service": "[Service]\nExecStart=/usr/bin/python -m scripts.service",
    })
    details = {}
    found = audit.inventory(tmp_path, details=details)["python"]["legacy_checkout_literals"]
    assert found["files"] == 2
    assert found["agent_or_service"] == ["scripts/helper.py"]
    assert found["possible_paths_overlap"]["service_entry"] == 1
    assert details["scripts/optional.py"]["legacy_checkout_literal"]
    assert "agent_and_api" in details["scripts/helper.py"]["possible_from"]


def test_nested_rust_modules_include_tables_and_separate_stale_copies(tmp_path):
    prefix = "runners/toy/"
    _track(tmp_path, {prefix + path: text for path, text in {
        "Cargo.toml": '[package]\nname = "toy"',
        "src/lib.rs": "#[cfg(test)]\npub(crate) mod group;",
        "src/group/mod.rs": "mod more;",
        "src/group/more.rs": 'include!("table.rs");',
        "src/group/table.rs": "",
        "examples/sample.rs": "",
        "copy/examples/sample.rs": "",
    }.items()})
    crate = audit.inventory(tmp_path)["rust"]["runners/toy"]
    assert crate["entry_files"] == 2 and crate["declared_path"] == 5
    assert crate["no_declaration_path"] == [prefix + "copy/examples/sample.rs"]


def test_import_groups_and_optional_test_consumers_are_traced_without_running_them():
    import ast

    tree = ast.parse("""
RUNTIME = ("domains.reader", "domains.agent")
UNUSED = ("domains.spare",)
for module in RUNTIME:
    import_module(module)
for module in UNUSED:
    log(module)
reader = pytest.importorskip("substrate_rs.models")
""")
    assert set(audit.import_names(tree, "scripts/launch.py")) == {
        "domains.reader", "domains.agent", "substrate_rs.models"}


def test_activity_tracks_native_slots_even_if_names_are_shared():
    from scripts import measure_ocelot_utilisation as measure

    slots = [("shared", 13, 7, 0), ("shared", 8, 4, 1), ("other", 4, 2, 1),
             ("idle", 0, 0, 0)]
    rules = [{"name": "shared", "area": "read", "latency_class": "soft_realtime"},
             {"name": "shared", "area": "write"},
             {"name": "other", "area": "always", "latency_class": "hard_realtime"},
             {"name": "idle", "area": "unused"}]
    details = {}
    owners = {0: "reader", 1: "writer", 2: "writer"}
    result = measure.activity(slots, owners, details, rules=rules)
    assert result["processed_slots"] == 3 and result["processed_providers"] == 2
    assert result["progressing_slots"] == 2
    assert result["progressing_providers"] == ["writer"]
    assert result["processed_non_hard_areas"] == ["read", "write"]
    assert result["progressing_non_hard_areas"] == ["write"]
    assert result["progress_without_receipt"] == []
    assert details["probed_slots"][1]["provider"] == "writer"
    assert details["probed_slots"][1]["area"] == "write"
    assert details["probed_slots"][2]["latency_class"] == "hard_realtime"
    assert measure.activity(slots, {1: "", 2: "writer"}, rules=rules)["progress_without_receipt"] == ["shared"]
    with pytest.raises(ValueError, match="rule store changed"):
        measure.activity(slots, owners, rules=rules[:-1])
    with pytest.raises(ValueError, match="slot 0"):
        measure.activity(slots, owners, rules=rules[::-1])


def test_only_explicitly_separate_installers_excuse_an_unresolved_dependency(tmp_path):
    from scripts import measure_ocelot_utilisation as measure

    (tmp_path / "external.json").write_text('{"id":"external","self_load_only":true}')
    (tmp_path / "other.json").write_text('{"id":"wrong","self_load_only":true}')
    (tmp_path / "invalid.json").write_text("{")
    boot = {"selected": 1, "rule_slots": 1, "missing": [], "unexpected": [],
            "unattributed_slots": []}
    report = {"unresolved_dependencies": [("host", "external")]}
    checked = measure.loader_summary(report, tmp_path)
    assert checked["on_demand_dependencies"] == [("host", "external")]
    assert not measure.failures({"boot": boot, "loader": checked})
    missing = [("host", key) for key in ("absent", "invalid", "other")]
    report["unresolved_dependencies"].extend(missing)
    checked = measure.loader_summary(report, tmp_path)
    assert checked["unresolved_dependencies"] == missing
    checked["unresolved_content_references"] = ["unsupported"]
    checked["unresolved_relations"] = 2
    checked["selection_complete"] = False
    errors = measure.failures({"boot": dict(boot, unattributed_slots=[0]), "loader": checked,
                               "activity": {"passed": True, "progressing_slots": 0,
                                            "progress_without_receipt": ["shared"]}})
    assert set(errors) == {"unresolved_dependencies", "unresolved_content_references",
                           "unresolved_relations", "incomplete_selection", "unattributed_slots",
                           "probe", "progress_without_receipt"}


def test_seed_tasks_need_a_link_enablement_and_non_hard_consumer(tmp_path):
    import json

    def recruit(area, enabled=True, linked=True):
        actions = [["add_node", "task", "SystemTwoTaskSet",
                    {"area": area, "enabled": enabled}]]
        if linked:
            actions.append(["add_edge", "request", "recruits_task_set", "task"])
        return {"name": f"request_{area}", "effects": actions, "latency_class": "hard_realtime"}

    seed = {
        "area": "plan", "latency_class": "soft_realtime",
        "rules": [
            {"name": "make_plan"},
            {"name": "handle_probe", "area": "probe", "latency_class": "hard_realtime"},
            {"name": "inactive", "area": "probe", "active": False},
            {"name": "free", "area": "independent", "latency_class": "background"},
            recruit("plan"), recruit("probe"), recruit("unused", enabled="yes"),
            recruit("unlinked", linked=False),
        ],
    }
    _track(tmp_path, {"seeds/plan.json": json.dumps(seed)})
    details = {}
    report = audit.inventory(tmp_path, details=details)["seed_scheduling"]
    assert report["linked_areas_without_matching_rules"] == ["probe"]
    assert report["areas_without_literal_seed_task"] == ["independent"]
    assert report["tasks_without_literal_enablement"] == ["seeds/plan.json#request_unused"]
    assert report["tasks_without_local_recruitment"] == ["seeds/plan.json#request_unlinked"]
    assert report["non_hard_rules_by_area"] == {"plan": 1, "independent": 1}
    assert details["seeds/plan.json"]["rule_latency_classes"] == {
        "hard_realtime": 5, "soft_realtime": 1, "background": 1,
    }


def test_execution_inventory_distinguishes_an_import_from_a_call_and_rejects_bad_runs(tmp_path):
    import json

    _track(tmp_path, {audit.CODING_CLI: "import domains.caller",
                      "scripts/ocelot_api.py": "import domains.other",
                      "domains/caller.py": "import domains.other", "domains/other.py": ""})
    path = tmp_path / "probe.json"
    data = {"schema": "ocelot.utilisation.calls.v1", "commit": "11" * 20,
            "exit": 0, "suites": ["tests/test_caller.py"], "called": ["domains/caller.py"]}
    path.write_text(json.dumps(data))
    details = {}
    result = audit.inventory(tmp_path, details=details, calls=[path])
    assert result["execution"]["entered"] == 1
    assert result["execution"]["called_in"] == {"domains/caller.py": ["probe"]}
    assert result["execution"]["without_observed_python_call"] == ["domains/other.py"]
    overlap = result["execution"]["overlap_with_possible_paths"]
    assert overlap["coding_cli"] == {"reachable": 2, "entered_during_tests": 1}
    assert overlap["agent_and_api"] == {"reachable": 1, "entered_during_tests": 0}
    assert audit.inventory(tmp_path, calls=[path]) == result
    assert details["domains/caller.py"]["called_in"] == ["probe"]
    assert "called_in" not in details["domains/other.py"]
    assert "start_commit" not in result["execution"]["successful_runs"]["probe"]
    path.write_text(json.dumps(dict(data, start_commit="22" * 20)))
    runs = audit.inventory(tmp_path, calls=[path])["execution"]["successful_runs"]
    assert runs["probe"]["start_commit"] == "22" * 20
    assert runs["probe"]["commit"] == data["commit"]
    for change in ({"exit": 1}, {"called": ["outside.py"]}, {"suites": []}):
        path.write_text(json.dumps(dict(data, **change)))
        with pytest.raises(ValueError):
            audit.inventory(tmp_path, calls=[path])


def test_optional_tracer_records_only_function_execution_and_releases_monitor(tmp_path):
    import sys
    from scripts.trace_ocelot_tests import CallRecorder

    if not hasattr(sys, "monitoring"):
        pytest.skip("Python 3.12+ only")
    recorder = CallRecorder(tmp_path / "calls.json")
    recorder.prefix = str(tmp_path) + "/"
    try:
        recorder.pytest_runtest_logstart("tests/demo.py::test_run", None)
        tool = recorder.tool
        namespace = {}
        for name in ("domains/unused.py", "domains/used.py"):
            exec(compile("def run(): return 1", str(tmp_path / name), "exec"), namespace)
        assert not recorder.entered
        assert namespace["run"]() == 1
        assert recorder.entered == {"domains/used.py"}
    finally:
        recorder.close()
    assert sys.monitoring.get_tool(tool) is None


def test_measurement_cannot_pass_when_a_post_install_provider_failed(tmp_path):
    from scripts import measure_ocelot_utilisation as measure

    loader = measure.loader_summary({"self_model_failed": "program inventory failed"}, tmp_path)
    result = {"boot": {"missing": [], "unexpected": [], "unattributed_slots": [],
                       "selected": 1, "rule_slots": 1}, "loader": loader,
              "repeat": {"passed": False}}
    assert measure.failures(result) == ["provider_errors", "repeat"]


def test_coding_probe_requires_executable_results_beyond_the_examples(monkeypatch):
    from contextlib import closing
    from domains import prog_synthesis
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as world:
        measure.coding_readers(world)
        result = measure.probe_coding(world)
        assert result["area_round_trip"] and result["passed"]
        assert result["corresponding_rows"] and result["one_example"] and result["declined_edit"]
        assert result["edit_transfer"] and result["edit_answer"] and result["linked_edit"] and result["keyed_edits"]
        assert result["contained_edit"] and result["subtree"] and result["chain"] and result["relocation"]
        assert result["function_transfer"] and result["clarification"]
        assert result["computed_edit"] and result["checked_edit"] and result["inferred_structure"]
        assert result["scope_answer"] and result["shared_scope"] and result["inferred_frame"] and result["layout"]
        assert result["paired_changes"] and result["extension"]
        assert result["members"] and result["copied_context"] and result["neighbours"] and result["working_sequence"]
        assert result["inferred_label"] and result["condition"]
        assert result["learned_instruction"] and result["prerequisite"] and result["declaration"]
        assert result["verified"] == result["held_out"] == 3

        # The label "accepted" alone supplies no executable evidence.
        monkeypatch.setattr(prog_synthesis, "synthesize_from_request",
                            lambda *args: {"status": "accepted",
                                           "program": world.s.add_node("Program", {})})
        invalid = measure.probe_coding(world)
        assert invalid["area_round_trip"]
        assert not invalid["passed"] and invalid["verified"] == 0
        assert invalid["edit_transfer"] and invalid["function_transfer"]
        assert invalid["computed_edit"] and invalid["checked_edit"]
        assert invalid["learned_instruction"] and invalid["prerequisite"] and invalid["declaration"]


def test_checked_edit_needs_readings_and_observed_outcomes():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    for rule in ("binding_locate_loss", "binding_readback", "binding_assess", "binding_remember",
                 "binding_plan_effect", "binding_test_effect", "binding_plan_placements", "binding_check_placements",
                 "binding_question_site", "binding_advance_sequence", "binding_confirm_sequence",
                 "binding_sequence_readback",
                 "binding_sequence_assess", "binding_sequence_remember", "binding_observe_order", "binding_recall_order",
                 "binding_check_callers", "binding_test_joint", "binding_teach_routine",
                 "binding_recall_routine", "binding_expand_routine"):
        with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
            assert measure.probe_checked_edit(world)
            assert world.inner.remove_rule(world.inner.rule_names().index(rule))
            assert not measure.probe_checked_edit(world)


def test_coding_probe_needs_a_live_transfer_rule():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_predict"))
        result = measure.probe_coding(world)
        assert result["verified"] == 3 and result["area_round_trip"]
        assert not result["edit_transfer"] and not result["contained_edit"] and not result["passed"]
        assert not result["subtree"] and not result["copied_context"]
        assert result["function_transfer"] and not result["computed_edit"]
        assert not result["learned_instruction"] and not result["prerequisite"] and not result["declaration"]


def test_coding_probe_needs_the_function_rules():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("function_search"))
        result = measure.probe_coding(world)
        assert result["verified"] == 3 and result["edit_transfer"]
        assert not result["function_transfer"] and not result["condition"] and not result["passed"]
        assert not result["computed_edit"]


@pytest.mark.parametrize("rule", ["function_project", "function_recall"])
def test_collection_probe_requires_projection_and_recall(rule):
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_collection(world)
        assert world.inner.remove_rule(world.inner.rule_names().index(rule))
        assert not measure.probe_collection(world)
        assert measure.probe_condition(world)


def test_completing_two_words_needs_all_three_graph_rules_in_addition_to_interpreting_the_instruction():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    for rule in ("binding_find_words", "binding_locate_word", "binding_check_words"):
        with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
            assert measure.probe_completion(world)
            assert world.inner.remove_rule(world.inner.rule_names().index(rule))
            assert not measure.probe_completion(world)
            assert measure.probe_instruction(world)


def test_joint_probe_needs_group_selection_even_when_individual_checks_work():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_function_group(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("function_group_choose"))
        assert not measure.probe_function_group(world)
        assert measure.probe_function_tests(world)


def test_function_testing_probe_depends_on_the_graph_comparison():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_function_tests(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("function_compare"))
        assert not measure.probe_function_tests(world)
        assert measure.probe_records(world)


def test_missing_record_shape_rule_only_blocks_inferred_schemas():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_records(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("function_record_shape"))
        assert not measure.probe_records(world)
        assert not world.s.nodes("FunctionRecords")
        assert measure.probe_collection(world)


def test_calculation_probe_depends_on_the_same_agent_and_the_choice_of_unit():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert not measure.probe_calculation(world)
        assert measure.probe_function(world)
        assert measure.probe_calculation(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_choose_unit"))
        assert not measure.probe_calculation(world)


def test_coding_probe_needs_the_graph_to_locate_a_condition():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("function_locate"))
        result = measure.probe_coding(world)
        assert not result["condition"] and not result["passed"]
        assert result["function_transfer"] and result["clarification"] and result["learned_instruction"]


def test_coding_probe_cannot_pass_without_asking_for_evidence(monkeypatch):
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        learn = world.learn_function

        def without_questions(*args, **kwargs):
            return {**learn(*args, **kwargs), "question": None}

        monkeypatch.setattr(world, "learn_function", without_questions)
        result = measure.probe_coding(world)
        assert result["function_transfer"] and result["edit_transfer"]
        assert not result["clarification"] and not result["passed"]


def test_coding_probe_needs_the_rule_that_records_a_real_answer():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_teach_answer"))
        result = measure.probe_coding(world)
        assert result["edit_transfer"] and result["function_transfer"] and result["clarification"]
        assert not result["edit_answer"] and not result["passed"] and not result["relocation"]
        assert not result["working_sequence"] and not result["inferred_label"]
        assert not result["learned_instruction"] and result["prerequisite"]


def test_coding_probe_needs_selection_by_the_observed_change():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_find_links"))
        result = measure.probe_coding(world)
        assert result["edit_answer"] and result["edit_transfer"]
        assert not result["linked_edit"] and not result["passed"]


def test_coding_probe_needs_the_whole_keyed_review():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_require_keys"))
        result = measure.probe_coding(world)
        assert result["linked_edit"] and result["edit_answer"]
        assert not result["keyed_edits"] and not result["passed"]


def test_coding_probe_needs_live_unit_selection_and_extraction():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    for rule, affected, intact in [("binding_choose_unit", "inferred_label", "working_sequence"),
                                    ("binding_isolate", "working_sequence", "inferred_label"),
                                    ("binding_interpret", "learned_instruction", "inferred_label"),
                                    ("binding_prerequisites", "prerequisite", "learned_instruction"),
                                    ("binding_check_prerequisites", "prerequisite", "learned_instruction"),
                                    ("binding_choose_projection", "prerequisite", "learned_instruction"),
                                    ("binding_refine_projection", "extension", "paired_changes"),
                                    ("binding_compose", "prerequisite", "learned_instruction")]:
        with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
            assert world.inner.remove_rule(world.inner.rule_names().index(rule))
            result = measure.probe_coding(world)
            assert not result[affected] and not result["passed"]
            assert result[intact] and result["condition"] and result["contained_edit"]
            assert result["neighbours"] == (rule != "binding_isolate")
            assert result["corresponding_rows"]
            if rule in {"binding_choose_unit", "binding_choose_projection", "binding_isolate"}:
                assert not result["one_example"]
                assert not result["paired_changes"]
                assert not result["subtree"] and not result["chain"] and not result["relocation"] and not result["copied_context"]
            if rule in {"binding_choose_unit", "binding_choose_projection"}:
                assert not result["extension"]
                assert not result["inferred_structure"] and not result["scope_answer"] and not result["inferred_frame"]
                assert not result["shared_scope"] and not result["layout"] and not result["members"]


@pytest.mark.parametrize("rule", ["binding_ask_scope", "binding_answer_scope"])
def test_scope_response_needs_a_live_interaction(rule):
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_scope(world)
        assert world.inner.remove_rule(world.inner.rule_names().index(rule))
        assert not measure.probe_scope(world)
        assert measure.probe_frame(world)


@pytest.mark.parametrize("rule", ["binding_preserve_answer", "binding_refuse_answer"])
def test_a_declined_change_needs_both_an_exclusion_and_a_stale_reply(rule):
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_declined_edit(world)
        assert world.inner.remove_rule(world.inner.rule_names().index(rule))
        assert not measure.probe_declined_edit(world)
        assert measure.probe_transfer(world)


def test_shared_roles_survive_only_with_graph_support():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_shared_scope(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_retain_scope"))
        assert not measure.probe_shared_scope(world)
        assert measure.probe_scope(world)


def test_layout_requires_the_saved_reading_even_on_recall():
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_layout(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_retain_layout"))
        assert not measure.probe_layout(world)
        assert measure.probe_structure(world)


@pytest.mark.parametrize("rule", ["binding_compare_rows", "binding_answer_rows", "binding_rows_review",
                                  "binding_rows_readback", "binding_rows_assess", "binding_rows_remember"])
def test_an_inferred_follow_up_depends_on_its_comparison_and_approval(rule):
    from contextlib import closing
    from scripts import measure_ocelot_utilisation as measure
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=measure.CODING_SEEDS)) as world:
        assert measure.probe_corresponding_rows(world)
        assert world.inner.remove_rule(world.inner.rule_names().index(rule))
        assert not measure.probe_corresponding_rows(world)
        assert measure.probe_one_example(world)
