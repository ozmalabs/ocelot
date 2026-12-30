"""Named checks are evidence about a rendered change. They cannot teach one."""
from contextlib import closing
from itertools import product
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest
from substrate_rs import NodeID

import domains
from evaluation.repository_coding.observed_transfers import evidence, teach
from scripts.practice_checks import compare
from substrate.world_adapter import WorldAdapter


SOURCE = "east = lambda count: notify(count)\nwest = lambda text: notify(text)\n"
INSTRUCTION = "carry alert into notify"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def agent(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("a learned preview used the repository runner")

    # A larger suite can have loaded the editor already. Trap calls to
    # that copy as well as fresh imports, without loading it ourselves.
    editor = sys.modules.get("domains.repository_coding")
    if editor is not None:
        monkeypatch.setattr(editor, "_run", unexpected)
    monkeypatch.delattr(domains, "repository_coding", raising=False)
    monkeypatch.setitem(sys.modules, "domains.repository_coding", None)
    with closing(WorldAdapter(seeds=())) as world:
        assert teach(world, "py", "auto")["status"] == "supported"
        yield world


def preview(agent, source=SOURCE, line=1, extra=None):
    path = "app.py"
    sources = {path: source}
    runs = [dict(name="message", steps=[dict(site=str(line), actual=0, expected=1)]),
            dict(name="legacy", steps=[dict(site=str(3 - line), actual=1, expected=1)])]
    report = evidence(path, source, runs)
    if extra is not None:
        sources = {"control.py": extra, path: source}
        report["sources"]["control.py"] = digest(extra)
        for run in runs:
            run["steps"][0]["site"] = path + ":" + run["steps"][0]["site"]
    return agent.preview_working_files(sources, instruction=INSTRUCTION, observations=report)


def check(edit, version, passed, failed):
    return dict(suite_sha256=digest("tests"), passed=passed, failed=failed,
                sources={v["path"]: v[version] for v in edit.get("files", [edit])})


def observations(edit):
    return dict(parent=check(edit, "before", ["other", "legacy"], ["message"]),
                candidate=check(edit, "after", ["message", "other"], ["legacy"]))


def test_a_fixed_symptom_and_a_broken_control_rule_out_only_the_same_change(agent, tmp_path):
    result = preview(agent)
    assert result["changed"] == [1]
    report = observations(result)
    record = agent.record_code_checks(result["request_id"], **report)
    assert record == dict(status="regressed", regressed=["legacy"], fixed=["message"], still_failing=[],
                          preserved=1, source="reported_observations", patch_sha256=digest(result["patch"]),
                          comparison_id=record["comparison_id"])
    agent.save(tmp_path / "checked")
    with closing(WorldAdapter.load(tmp_path / "checked")) as loaded:
        report["candidate"]["passed"].reverse()
        assert loaded.record_code_checks(result["request_id"], **report) == record
        assert loaded.s.nodes("BindingCheck") == [NodeID(record["comparison_id"])]
        assert len(loaded.s.nodes("BindingExample")) == 2
        denied = preview(loaded)
        assert denied["status"] == "needs_clarification" and denied["pattern"] == "refuted"
        assert denied["refutations"][0]["comparison_id"] == record["comparison_id"]
        assert not denied["patch"] and denied["before"] == denied["after"] and not denied["changed"]
        with pytest.raises(ValueError):
            loaded.record_code_checks(denied["request_id"], **report)
        explicit = loaded.preview_working_edits("app.py", SOURCE, instruction=INSTRUCTION, target_sites=["1"])
        assert not explicit["patch"] and explicit["refutations"] == denied["refutations"]
        assert preview(loaded, line=2)["changed"] == [2]
        assert preview(loaded, source=SOURCE + "# revision\n")["changed"] == [1]
        assert not loaded.preview_working_edits("app.py", SOURCE, instruction=INSTRUCTION)["patch"]


def test_checks_cannot_erase_a_counterexample_or_promote_a_new_lesson(agent):
    result = preview(agent)
    report = observations(result)
    good = dict(report["candidate"], passed=["message", "legacy", "other"], failed=[])
    fixed = agent.record_code_checks(result["request_id"], **dict(report, candidate=good))
    assert fixed["status"] == "improved" and fixed["fixed"] == ["message"]
    assert preview(agent)["patch"] == result["patch"]
    partial = dict(report["candidate"], passed=["legacy", "other"], failed=["message"])
    unfinished = agent.record_code_checks(result["request_id"], **dict(report, candidate=partial))
    assert unfinished["status"] == "incomplete"
    assert agent.record_code_checks(result["request_id"], **dict(report, candidate=good)) == fixed
    assert [r["comparison_id"] for r in preview(agent)["refutations"]] == [unfinished["comparison_id"]]
    assert len(agent.s.nodes("BindingCheck")) == len(agent.s.nodes("BindingExample")) == 2


def test_incomplete_inconsistent_or_unbound_reports_leave_no_evidence(agent):
    result = preview(agent, extra="# keep me\n")
    request = NodeID(result["request_id"])
    original = agent.s.node(request)
    report = observations(result)
    before, after = report.values()
    wrong = dict(after, sources=before["sources"])
    changed = dict(after, sources={**after["sources"], "control.py": digest("different")})
    missing = dict(after, sources={"app.py": after["sources"]["app.py"]})
    for invalid in [None, {}, wrong, changed, missing, dict(after, suite_sha256="0" * 64),
                    dict(after, passed=["message"]), dict(after, failed=["other", "legacy"]),
                    dict(after, passed=["message"] * 2), dict(after, failed="legacy"),
                    dict(after, failed=[False]), dict(after, passed=[""]), dict(after, run="command")]:
        with pytest.raises(ValueError):
            agent.record_code_checks(request.value, parent=before, candidate=invalid)
    for p, c in [(dict(before, passed=["message", "other"], failed=["legacy"]), after),
                 (dict(before, passed=["other"]), dict(after, failed=[])),
                 (dict(before, failed=[]), dict(after, passed=["other"])),
                 (dict(before, passed=["other"], failed=["message", "legacy"]), after)]:
        with pytest.raises(ValueError):
            agent.record_code_checks(request.value, parent=p, candidate=c)
    assert agent.s.node(request) == original
    assert not agent.s.nodes("BindingCheck")
    assert agent.record_code_checks(request.value, **report)["status"] == "regressed"
    retry = preview(agent, extra="# keep me\n")
    assert not retry["patch"] and all(v["before"] == v["after"] for v in retry["files"])


@pytest.mark.parametrize("attribute", ["runs", "instruction", "document", "rendered", "receipt", "lesson", "owner"])
def test_observations_are_bound_to_the_request_that_supplied_the_edit(agent, attribute):
    result = preview(agent)
    request = NodeID(result["request_id"])
    agent.s.set_attr(request, attribute, None)
    with pytest.raises(ValueError):
        agent.record_code_checks(request.value, **observations(result))
    assert not agent.s.nodes("BindingCheck")


@pytest.mark.parametrize("rule", ["binding_readback", "binding_assess", "binding_remember"])
def test_checking_depends_on_the_graph(agent, rule):
    assert agent.inner.remove_rule(agent.inner.rule_names().index(rule))
    with pytest.raises(ValueError):
        result = preview(agent)
        assert rule != "binding_readback"
        agent.record_code_checks(result["request_id"], **observations(result))
    assert not agent.s.nodes("BindingCheck")


def test_ordered_results_cover_every_outcome_for_four_named_checks(agent):
    request = NodeID(preview(agent)["request_id"])
    names = {"a", "b", "c", "d"}
    passes = [{k for k, bit in zip(sorted(names), row) if bit} for row in product(range(2), repeat=4)]
    term = compare()
    for old, new in product(passes, repeat=2):
        values = {name: dict(passed=sorted(p), failed=sorted(names - p))
                  for name, p in (("parent", old), ("candidate", new))}
        agent.s.set_attr(request, "reported", values)
        result = agent.inner.evaluate(term, {"request": request})
        expected = ("regressed" if old - new else "incomplete" if names - new else
                    "improved" if new - old else "preservation_only")
        assert result == dict(status=expected, regressed=sorted(old - new), fixed=sorted(new - old),
                              still_failing=sorted(names - old - new), preserved=len(old & new))


def test_an_untraced_preview_can_preserve_checks_without_fixing_one(agent):
    before = "x = f(a)\ny = f(b)\nz = f(c)\n"
    edit = agent.preview_working_edits("lib.py", before.replace("f(", "g(", 2), parent=before)
    assert edit["method"] == "record" and edit["changed"] == [3]
    result = agent.record_code_checks(edit["request_id"], parent=check(edit, "before", ["a"], []),
                                      candidate=check(edit, "after", ["a"], []))
    assert result["status"] == "preservation_only" and result["preserved"] == 1 and not result["fixed"]


def test_cli_keeps_failed_checks_without_changing_the_source(agent, tmp_path):
    edit = preview(agent)
    agent.save(tmp_path / "asked")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text(SOURCE)
    report = tmp_path / "results.json"
    report.write_text(json.dumps(observations(edit)))

    def cli(start, end, *args):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root,
                   "--load-session", tmp_path / start, "--save-session", tmp_path / end, "--json", *args]
        run = subprocess.run(command, capture_output=True, text=True, timeout=30,
                             cwd=Path(__file__).resolve().parents[1])
        assert run.returncode == 2, run
        assert (root / "app.py").read_text() == SOURCE
        return json.loads(run.stdout), run.stderr

    check_args = ["--record-checks", str(edit["request_id"]), "--observations", report]
    comparison, _ = cli("asked", "checked", *check_args)
    assert comparison["status"] == "regressed"
    assert cli("checked", "again", *check_args)[0] == comparison
    held, reason = cli("again", "held", "--file", "app.py", "--ask-edit", INSTRUCTION,
                       "--target-site", "1", "--explain")
    assert "rules out this change" in reason and "legacy" in reason
    assert not held["patch"] and held["refutations"][0]["comparison_id"] == comparison["comparison_id"]
