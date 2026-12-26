"""Exercise the inventory on isolated, deliberately incomplete source trees."""

import subprocess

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
