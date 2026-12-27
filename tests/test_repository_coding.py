"""Public entry points for the Rust coding engine, including reviewed writes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from domains import repository_coding as coding
from scripts import ocelot_code as cli

ROOT = Path(__file__).resolve().parents[1]
TEACH = "Teach charge from `price(item)` to `cost(item)` varying item."
APPLY = "Apply charge in invoice."
REQUEST = TEACH + "\n" + APPLY
SOURCE = "def invoice(order):\n    return price(order)\n"
EXPECTED = SOURCE.replace("price(", "cost(")


@pytest.fixture()
def native():
    if not coding._ENGINE.is_file():
        pytest.skip("build with cargo build --locked --manifest-path runners/coding/Cargo.toml")


@pytest.fixture()
def world(native):
    from substrate.world_adapter import WorldAdapter

    agent = WorldAdapter(seeds=())
    try:
        yield agent
    finally:
        agent.close()


def test_world_fits_arithmetic_edits_and_retains_counterexamples(world):
    # A fixed fixture. The editor itself never imports workspace modules.
    source = ('"""Units in a dispatch."""\n'
              'def billed(boxes: int, per_box: int, damaged: int) -> int:\n'
              '    """Drop damaged items."""\n'
              '    return boxes * per_box + damaged  # count\n')
    request = ("Fit return of billed from `[[2,5,1,9],[3,4,2,10],[1,7,0,7],[6,8,4,44]]` "
               "check `[[0,8,0,0],[12,7,3,81]]`.")
    result = world.propose_code_change(request, {"dispatch.py": source})
    assert result["status"] == "proposed", result
    changed = result["revisions"][0]["updated"]
    assert changed.startswith(source.split("return ")[0]) and changed.endswith("  # count\n")
    scope = {"__builtins__": {"int": int}}
    exec(compile(changed, "dispatch.py", "exec", dont_inherit=True), scope)
    for boxes in (1, 9, 13):
        for per_box in (2, 6, 15):
            for damaged in (0, 1, 2):
                assert scope["billed"](boxes, per_box, damaged) == boxes * per_box - damaged
    assert world.propose_code_change(request, {"dispatch.py": changed})["status"] == "already_satisfied"
    assert not result["lesson_ids"]
    counterexample = request.replace("12,7,3,81", "12,7,3,82")
    refused = world.propose_code_change(counterexample, {"dispatch.py": source})
    assert refused["status"] == "needs_clarification"
    assert not refused["revisions"] and not refused["patch"]
    trials = [world.s.node(n)["attrs"] for n in world.s.nodes("CodeExpressionCandidate")]
    assert len({trial["expression"] for trial in trials}) == 1
    assert sorted(t["check_failures"] for t in trials) == ["0", "1"]
    assert not world.s.nodes("CodeDemonstration")


def test_world_teaches_then_transfers_after_reload(world, tmp_path):
    sources = {"bill.py": SOURCE + "# private surrounding code\n"}
    result = world.propose_code_change(REQUEST, sources)
    assert result["status"] == "proposed"
    assert result["revisions"][0]["updated"] == EXPECTED + "# private surrounding code\n"
    assert sources["bill.py"].startswith(SOURCE)
    lesson, = result["lesson_ids"]
    assert "private surrounding code" not in json.dumps(result["native_graph"])
    checkpoint = tmp_path / "coding.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        cmd = "Apply charge in quote."
        other = {"sales.mjs": "function quote(product) { return price(product); }\n"}
        assert restored.propose_code_change(cmd, other)["status"] == "needs_clarification"
        transfer = restored.propose_code_change(cmd, other, lessons=[lesson])
        assert transfer["status"] == "proposed"
        assert transfer["revisions"][0]["updated"] == other["sales.mjs"].replace("price", "cost")
        request = next(n for n in restored.s.nodes("CodeChangeRequest")
                       if int(n.value) == transfer["request_id"])
        used, = restored.inner.neighbours(request, "uses_demonstration")
        assert int(used.value) == lesson
        assert transfer["lesson_ids"] == [lesson]
        assert list(restored.s.nodes("CodeDemonstration")) == [used]
        assert restored.s.node(request)["attrs"]["instructions"] == cmd
        assert coding.read_lessons(restored, [lesson]) == [(used, TEACH)]
        assert "price(product)" in other["sales.mjs"]
        for ids in ([lesson, lesson], [result["request_id"]], ["unknown"], [True]):
            with pytest.raises(ValueError):
                restored.propose_code_change(cmd, other, lessons=ids)
        restored.inner.set_attr(used, "example", TEACH + "\n" + APPLY)
        with pytest.raises(ValueError, match="unverified"):
            restored.propose_code_change(cmd, other, lessons=[lesson])
    finally:
        restored.close()


@pytest.mark.parametrize("text,status", [
    (EXPECTED, "already_satisfied"),
    (SOURCE + "\n" + SOURCE, "needs_clarification"),
    ("def invoice(:", "needs_clarification"),
])
def test_only_a_demonstrated_edit_can_be_reused(world, text, status):
    result = world.propose_code_change(REQUEST, {"test.py": text})
    assert result["status"] == status
    assert not result["patch"] and not result["lesson_ids"]
    seen, = world.s.nodes("CodeDemonstration")
    with pytest.raises(ValueError, match="unverified"):
        world.propose_code_change(APPLY, {"test.py": SOURCE}, lessons=[int(seen.value)])


def test_multi_file_failure_has_no_partial_release_or_lesson(world):
    plan = f"{TEACH}\nIn a.py\n{APPLY}\nIn b.rs\nApply charge in missing."
    inputs = {"a.py": SOURCE, "b.rs": "fn tax(value: u64) -> u64 { price(value) }\n"}
    result = world.propose_code_change(plan, inputs)
    assert result["status"] == "needs_clarification"
    assert "b.rs" in result["reason"]
    assert not (result["patch"] or result["revisions"] or result["lesson_ids"])
    assert not list(world.s.nodes("CodeProposal"))
    assert list(world.s.nodes("CodeClarification"))
    complete = world.propose_code_change(plan.replace("missing", "tax"), inputs)
    assert complete["status"] == "proposed"
    assert [r["updated"] for r in complete["revisions"]] == [
        EXPECTED, inputs["b.rs"].replace("price", "cost"),
    ]


def test_preview_cli_preserves_bytes_and_never_runs_source(native, tmp_path, capsys):
    src = "\ufeffraise RuntimeError('do not run')\n" + SOURCE
    raw = src.replace("\n", "\r\n").encode()
    path = tmp_path / "bill.py"
    path.write_bytes(raw)
    orders = tmp_path / "request.txt"
    orders.write_text(REQUEST)
    args = ["--root", str(tmp_path), "--file", "bill.py", "--json"]
    assert cli.main(args + ["--instructions-file", str(orders)]) == 0
    result = json.loads(capsys.readouterr().out)
    revision, = result["revisions"]
    assert revision["before"] == hashlib.sha256(raw).hexdigest()
    assert revision["updated"].encode() == raw.replace(b"price(", b"cost(")
    assert path.read_bytes() == raw
    assert cli.main(args + ["--instruction", APPLY]) == 2
    failure = json.loads(capsys.readouterr().out)
    assert failure["status"] == "needs_clarification" and not failure["patch"]
    assert path.read_bytes() == raw


def test_path_and_input_boundaries(tmp_path):
    local = tmp_path / "file.py"
    local.write_text(SOURCE)
    (tmp_path / "link.py").symlink_to(local)
    for bad in ("link.py", "./file.py", "../file.py", str(local), ".git/file.py",
                ".ozagia/file.py", "file.txt", ""):
        with pytest.raises(ValueError):
            cli.preview(tmp_path, [bad], REQUEST)
    with pytest.raises(ValueError):
        cli.preview(tmp_path, ["file.py", "file.py"], REQUEST)
    local.write_bytes(b"x" * (cli.MAX_BYTES + 1))
    with pytest.raises(ValueError):
        cli.preview(tmp_path, ["file.py"], REQUEST)
    for invalid in (["x"], {1: ""}, {"a.py": b"wrong type"}):
        with pytest.raises(TypeError):
            coding.propose(REQUEST, invalid)
        with pytest.raises(TypeError):
            coding.discover("Check price", invalid)


def test_engine_failures_are_explicit(tmp_path, monkeypatch):
    monkeypatch.setattr(coding, "_ENGINE", tmp_path / "absent")
    with pytest.raises(FileNotFoundError, match="cargo build"):
        coding.propose(REQUEST, {"bill.py": SOURCE})
    coding._ENGINE.touch()

    def expired(*args, **kwargs):
        raise subprocess.TimeoutExpired("test", 60)

    monkeypatch.setattr(subprocess, "run", expired)
    with pytest.raises(TimeoutError, match="60 seconds"):
        coding.propose(REQUEST, {"bill.py": SOURCE})


@pytest.fixture()
def ozagia(native, monkeypatch):
    pytest.importorskip("ozagia")
    monkeypatch.setenv("OZAGIA_CONFIG", str(ROOT / ".ozagia.toml"))
    from ozagia.edit.dispatch import apply_edit_script

    return apply_edit_script


def test_ozagia_adapter_needs_fresh_preview_and_records_effect(ozagia, tmp_path):
    path = tmp_path / "bill.py"
    path.write_text(SOURCE)
    op = {"op": "instruct_change", "instructions": REQUEST}
    request = {"file": path.name, "engine": "ocelot_code", "ops": [op]}
    prepared = ozagia(tmp_path, request)
    assert not prepared["applied"] and path.read_text() == SOURCE
    assert prepared["engine"] == "ocelot_code"
    reviewed = dict(request, base_sha256=prepared["base_sha256"], review=prepared["review"])
    changed = dict(op, instructions=REQUEST.replace("cost(", "due("))
    for invalid in (request, dict(reviewed, review="old"), dict(reviewed, ops=[changed])):
        with pytest.raises(ValueError):
            ozagia(tmp_path, invalid, write=True)
        assert path.read_text() == SOURCE
    with pytest.raises(ValueError, match="reviewed"):
        cli.edit(tmp_path, reviewed, write=True)
    applied = ozagia(tmp_path, reviewed, write=True)
    assert applied["verified"] and applied["applied"] and applied["backup"]
    assert path.read_text() == EXPECTED
    assert (tmp_path / applied["backup"]).read_text() == SOURCE
    assert applied["after"]["sha256"] == applied["observed_sha256"] == prepared["new_sha256"]
    assert applied["before"]["lines"] == applied["after"]["lines"] == 2
    with pytest.raises(ValueError):
        ozagia(tmp_path, reviewed, write=True)
    assert path.read_text() == EXPECTED


def test_cli_review_and_apply(ozagia, tmp_path, capsys):
    path = tmp_path / "bill.py"
    path.write_text(SOURCE)
    args = ["--root", str(tmp_path), "--file", path.name, "--json",
            "--instruction", TEACH, "--instruction", APPLY]
    with pytest.raises(SystemExit):
        cli.main(args + ["--apply"])
    assert cli.main(args + ["--prepare"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert path.read_text() == SOURCE
    apply = args + ["--apply", "--base-sha256", result["base_sha256"],
                    "--review", result["review"]]
    assert cli.main(apply) == 0
    assert json.loads(capsys.readouterr().out)["verified"]
    assert path.read_text() == EXPECTED


def _observation(proposal, stage, passed, failed):
    return {"suite_sha256": hashlib.sha256(b"pinned suite").hexdigest(),
            "sources": {r["path"]: r[stage] for r in proposal["revisions"]},
            "passed": passed, "failed": failed}


def test_checks_are_bound_to_an_edit_and_replayed_once(world, tmp_path):
    result = world.propose_code_change(REQUEST, {"bill.py": SOURCE})
    parent = _observation(result, "before", ["stable"], ["amount", "units"])
    new = _observation(result, "after", ["amount", "units", "stable"], [])
    comparison = world.record_code_checks(result["request_id"], parent=parent, candidate=new)
    assert comparison["status"] == "improved"
    assert comparison["fixed"] == ["amount", "units"] and comparison["preserved"] == 1
    assert comparison["regressed"] == comparison["still_failing"] == []
    proposal, = world.s.nodes("CodeProposal")
    assessment, = world.inner.neighbours(proposal, "assessed_by")
    assert int(assessment.value) == comparison["comparison_id"]
    assert len(list(world.inner.neighbours(assessment, "fixes"))) == 2
    assert world.s.node(assessment)["attrs"]["source"] == "reported_observations"
    checkpoint = tmp_path / "observed.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        new["passed"].reverse()
        again = restored.record_code_checks(result["request_id"], parent=parent, candidate=new)
        assert again["comparison_id"] == comparison["comparison_id"]
        assert list(restored.s.nodes("CodeBehaviorComparison")) == [assessment]
    finally:
        restored.close()


@pytest.mark.parametrize("control,observed,status", [
    ((["a"], []), (["a"], []), "preservation_only"),
    ((["a"], ["b"]), (["b"], ["a"]), "regressed"),
    (([], ["a", "b"]), (["a"], ["b"]), "incomplete"),
])
def test_non_discriminating_or_failing_checks_are_not_success(native, control, observed, status):
    result = coding.propose(REQUEST, {"bill.py": SOURCE})
    check = coding.compare(result, _observation(result, "before", *control),
                          _observation(result, "after", *observed))
    assert check["status"] == status
    assert check["regressed"] == sorted(set(control[0]) & set(observed[1]))
    assert check["still_failing"] == sorted(set(control[1]) & set(observed[1]))


def test_reject_unbound_or_partial_observations_without_mutating_graph(world):
    result = world.propose_code_change(REQUEST, {"bill.py": SOURCE})
    parent = _observation(result, "before", [], ["amount", "units"])
    new = _observation(result, "after", ["amount", "units"], [])
    for invalid in [dict(new, sources={}), dict(new, sources=parent["sources"]),
                    dict(new, suite_sha256="0" * 64), dict(new, passed=["amount"]),
                    dict(new, failed=["units"]), dict(new, passed=[]),
                    dict(new, passed=["amount", "amount"]), dict(new, execute=["anything"])]:
        with pytest.raises(ValueError):
            world.record_code_checks(result["request_id"], parent=parent, candidate=invalid)
    pending = world.propose_code_change(APPLY, {"bill.py": SOURCE})
    no_change = world.propose_code_change(REQUEST, {"bill.py": EXPECTED})
    for invalid in [pending["request_id"], no_change["request_id"], True, -1, 2**32-1]:
        with pytest.raises(ValueError):
            world.record_code_checks(invalid, parent=parent, candidate=new)
    assert not list(world.s.nodes("CodeBehaviorComparison"))


def test_status_flag_changes_observable_output_across_a_wrapper(world, tmp_path):
    """Run only this local fixture. A lost argument parses and loses the notice."""
    from shutil import which

    if not which("node"):
        pytest.skip("Node is needed to observe the local JavaScript fixture")
    source = """function watch(send) {
  function clearPanel() { send([]); }
  function refresh(status) {
    try { request(status); } catch (err) { clearPanel(); }
  }
  return refresh;
}
function layout() {
  const panel = make("ul");
  const draw = (rows) => {
    panel.hidden = rows.length === 0;
  };
  frame.append(panel);
  return { refresh: watch(rows => draw(rows)), draw };
}
"""
    command = ('On HTTP 429 in refresh announce "Slow down." with class "alert" '
               'as warning beside panel using limited.')
    proposal = coding.propose(command, {"example.js": source})
    assert proposal["status"] == "proposed"
    revised = proposal["revisions"][0]["updated"]
    assert "watch((rows, limited) => draw(rows, limited))" in revised

    def observe(fixture):
        stub = """
function request(status) { throw { status }; }
function make() { return { setAttribute() {} }; }
const frame = { append(...nodes) { this.nodes = nodes; } };
const ui = layout();
function read() { return frame.nodes[1]?.textContent ?? ""; }
const results = [];
ui.refresh(429); results.push(read());
ui.refresh(404); results.push(read());
ui.refresh(429); results.push(read());
ui.draw(["ok"]); results.push(read());
console.log(JSON.stringify(results));
"""
        out = subprocess.check_output(["node", "-e", fixture + stub], timeout=10)
        return json.loads(out)

    assert observe(source) == [""] * 4
    assert observe(revised) == ["Slow down.", "", "Slow down.", ""]
    goal = 'Show "Slow down." beside panel with class "alert" on HTTP 429 in refresh.'
    inferred = coding.discover(goal, {"views.js": source, "stats.js": "function refresh() {}"})
    assert inferred["status"] == "proposed", inferred
    updated = inferred["revisions"][0]["updated"]
    assert observe(updated) == observe(revised)
    assert coding.discover(goal, {"views.js": updated})["status"] == "already_satisfied"
    missing_argument = revised.replace("draw(rows, limited)", "draw(rows)")
    assert observe(missing_argument) == [""] * 4
    observations = {
        "source_sha256": hashlib.sha256(missing_argument.encode()).hexdigest(),
        "notice": "Slow down.",
        "observations": [
            {"status": 429, "flags": [True, True, False], "text": ""},
            {"status": 404, "flags": [False, False, False], "text": ""},
        ],
    }
    request = f'Repair HTTP 429 in refresh from `{json.dumps(observations)}`.'
    tie = coding.discover(goal, {"views.js": missing_argument, "also.js": revised},
                          instructions=request)
    assert tie["status"] == "needs_clarification" and not tie["patch"]
    assert "ambiguous source" in tie["reason"]
    repair = world.discover_code_change(
        goal, {"views.js": missing_argument, "stats.js": "function refresh() {}"},
        instructions=request)
    assert repair["status"] == "proposed", repair
    change, = repair["revisions"]
    assert change["path"] == "views.js" and change["updated"] == revised
    assert observe(change["updated"]) == ["Slow down.", "", "Slow down.", ""]
    checkpoint = tmp_path / "status.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        path = [restored.s.node(n)["attrs"] for n in restored.s.nodes("CodeStatusPropagation")]
        assert sorted(row["state"] for row in path) == ["argument_present", "missing_argument"]
        assert all(row["first_missing_at"] == "renderer" for row in path)
        replay = restored.replay_code_change(repair["request_id"], {"views.js": revised})
        assert replay["status"] == "already_satisfied" and not replay["patch"]
    finally:
        restored.close()


def test_requirements_review_preserves_source_bytes_and_marker_meaning(ozagia, tmp_path):
    from packaging.requirements import Requirement

    path = tmp_path / "requirements.txt"
    original = "# éclair\r\nzlib-alt  # shared\r\n  Input.Data[db]>=1.2,<2  # local".encode()
    path.write_bytes(original)
    # Ozagia's generic extension router only dispatches third-party engines
    # for .py. The CLI uses the governed preview and review for every type.
    task = "Limit input_data to Linux."
    prepared = cli.reviewed_edit(tmp_path, path.name, task)
    assert not prepared["applied"] and path.read_bytes() == original
    applied = cli.reviewed_edit(tmp_path, path.name, task, base_sha256=prepared["base_sha256"],
                                review=prepared["review"], apply=True)
    assert applied["verified"] and (tmp_path / applied["backup"]).read_bytes() == original
    assert path.read_bytes() == original.replace(b"<2", b'<2; sys_platform == "linux"')
    req = Requirement(path.read_text().splitlines()[-1].split("#")[0])
    assert req.extras == {"db"} and "1.8" in req.specifier and "2" not in req.specifier
    assert req.marker.evaluate({"sys_platform": "linux"})
    assert not req.marker.evaluate({"sys_platform": "darwin"})
    assert cli.preview(tmp_path, [path.name], task)["status"] == "already_satisfied"


@pytest.mark.parametrize("direct", [False, True])
def test_handle_lifetime_preserves_transaction_and_releases_on_every_exit(world, direct):
    source = (
        "class Channel:\n"
        "    def _stream(self, key):\n"
        "        obj = service.acquire(key)\n"
        "        obj.prepare()\n"
        "        return obj\n"
        "    def fetch(self, key):\n"
        "        with self._stream(key) as view:\n"
        "            return consume(view)\n"
    )
    command = "Close handles from service.acquire after use."
    if direct:
        source = ("class Channel:\n"
                  "    def fetch(self, key):\n"
                  "        with service.acquire(key) as view:\n"
                  "            return consume(view)\n")
        command = "Close direct handles from service.acquire after use."
    result = world.propose_code_change(command, {"channel.py": source})
    assert result["status"] == "proposed", result
    events = []
    view = object()

    def event(phase):
        events.append(phase)
        if phase == fail:
            raise RuntimeError(phase)

    class Handle:
        def acquire(self, key):
            assert key == 3
            event("acquire")
            return self

        def prepare(self):
            event("prepare")

        def __enter__(self):
            event("enter")
            return view

        def __exit__(self, kind, error, trace):
            event("rollback" if kind else "commit")

        def close(self):
            event("close")

    def consume(item):
        assert item is view
        event("body")
        return 42

    namespace = {"service": Handle(), "consume": consume}
    exec(compile(result["revisions"][0]["updated"], "channel.py", "exec", dont_inherit=True), namespace)
    client = namespace["Channel"]()
    for fail, expected in (
        (None, "acquire prepare enter body commit close"),
        ("acquire", "acquire"),
        ("prepare", "acquire prepare close"),
        ("enter", "acquire prepare enter close"),
        ("body", "acquire prepare enter body rollback close"),
        ("commit", "acquire prepare enter body commit close"),
        ("close", "acquire prepare enter body commit close"),
    ):
        events.clear()
        if direct:
            if fail == "prepare":
                continue
            expected = expected.replace(" prepare", "")
        if fail is None:
            assert client.fetch(3) == 42
        else:
            with pytest.raises(RuntimeError, match=f"^{fail}$"):
                client.fetch(3)
        assert events == expected.split()
    kind = "CodeDirectHandle" if direct else "CodeHandleLifetime"
    evidence = [world.s.node(n)["attrs"] for n in world.s.nodes(kind)]
    assert {v["phase"] for v in evidence} == {"unprotected", "guarded"}


def _git_snapshot(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", tmp_path, *args]).decode().strip()

    git("init", "-q")
    (tmp_path / "bill.py").write_text(SOURCE)
    (tmp_path / "notes.py").write_text("# invoice(order)\n")
    (tmp_path / "not code.py").write_text(SOURCE)
    (tmp_path / "link.py").symlink_to("bill.py")
    (tmp_path / "binary.py").write_bytes(b"def invoice(\0")
    (tmp_path / "bad.py").write_bytes(b"\xff")
    (tmp_path / "ignore.md").write_text(SOURCE)
    git("add", ".")
    git("-c", "user.name=fixture", "-c", "user.email=fixture@example.org",
        "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
    (tmp_path / "bill.py").write_text("raise RuntimeError('uncommitted')\n")
    git("add", "bill.py")
    (tmp_path / "untracked.py").write_text(SOURCE)
    return git("rev-parse", "HEAD")


def test_tests_at_requires_named_trusted_git_files_separate_from_the_implementation(tmp_path, capsys):
    head = _git_snapshot(tmp_path)
    args = ["--root", str(tmp_path), "--ticket", "Update invoice", "--repair", "--tests-at", head]
    for extra, error in [
        ([], "--tests-at needs"),
        (["--repair-suite", "link.py"], "no eligible sources"),
        (["--repair-pytest", "untracked.py"], "no eligible sources"),
        (["--repair-suite", "bill.py"], "would shadow"),
        (["--repair-suite", "bill.py", "--repair-suite", "tests/bill.py"], "distinct module names"),
        (["--repair-suite", "ignore.md"], "Python tests"),
        (["--repair-test", "bill.C.test_bill"], "--tests-at needs"),
    ]:
        with pytest.raises(SystemExit) as exc:
            cli.main([*args, *extra])
        assert exc.value.code == 2
        assert error in capsys.readouterr().err


def test_ticket_reads_only_committed_regular_objects(native, tmp_path, capsys):
    head = _git_snapshot(tmp_path)
    args = ["--root", str(tmp_path), "--ticket", "Migrate invoice to net pricing.", "--json"]
    assert cli.main(args) == 2
    first = json.loads(capsys.readouterr().out)
    assert first["commit"] == head and first["files"] == 2
    assert first["omitted"] == {"path_or_mode": 2, "binary_or_encoding": 2, "oversize": 0}
    assert first["leads"][0]["path"] == "bill.py"
    assert not first["patch"] and not first["revisions"]
    assert cli.main([*args, "--revision", head[:12], "--instruction", REQUEST]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["corpus_sha256"] == first["corpus_sha256"]
    assert result["revisions"][0]["updated"] == EXPECTED
    assert "uncommitted" in (tmp_path / "bill.py").read_text()
    assert cli.main([*args[:-1], "--file", "bill.py", "--instruction", REQUEST]) == 0
    io = capsys.readouterr()
    assert head in io.err and "bill.py:1" in io.err and "cost(order)" in io.out
    for extra in (["--apply"], ["--prepare"], ["--file", "link.py"],
                  ["--file", "bill.py", "--file", "untracked.py"], ["--revision", "--help"]):
        with pytest.raises(SystemExit):
            cli.main([*args, *extra])


def test_cli_saved_search_answer_replay_lessons_and_check_history(native, tmp_path, capsys):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    root = tmp_path / "repo"
    root.mkdir()
    head = _git_snapshot(root)
    base = ["--root", str(root), "--json"]

    def run(*args, status=0):
        assert cli.main([*base, *map(str, args)]) == status
        return json.loads(capsys.readouterr().out)

    question, answer, checked = [tmp_path / name for name in ("q.save", "a.save", "checked.save")]
    first = run("--ticket", "Update billing", "--save-session", question, status=2)
    assert question.stat().st_mode & 0o777 == 0o600
    question_bytes = question.read_bytes()
    second = run("--load-session", question, "--clarify", first["request_id"],
                 "--revision", head, "--instruction", REQUEST, "--save-session", answer)
    assert question.read_bytes() == question_bytes
    assert second["clarifies"] == first["request_id"]
    assert second["corpus_sha256"] == first["corpus_sha256"]
    assert second["revisions"][0]["updated"] == EXPECTED
    assert "uncommitted" in (root / "bill.py").read_text()
    plan = second["request_id"]
    lesson, = second["lesson_ids"]
    other = root / "another.py"
    other.write_text(SOURCE)
    saved = ("--load-session", answer)
    replay = run(*saved, "--file", other.name, "--replay", plan)
    assert replay["replayed_from"] == plan and replay["revisions"][0]["updated"] == EXPECTED
    taught = run(*saved, "--file", other.name, "--lesson", lesson, "--instruction", APPLY)
    assert taught["patch"] == replay["patch"] and taught["lesson_ids"] == [lesson]
    assert other.read_text() == SOURCE
    observations = tmp_path / "checks.json"
    pair = {"parent": _observation(second, "before", ["stable"], ["amount"]),
            "candidate": _observation(second, "after", ["amount", "stable"], [])}
    observations.write_text(json.dumps(pair))
    report = ("--observations", observations, "--record-checks", plan)
    result = run(*saved, *report, "--save-session", checked)
    assert result["fixed"] == ["amount"] and result["preserved"] == 1
    with closing(WorldAdapter.load(checked)) as restored:
        summary = coding.activity(restored)
        assert summary["requests"] == 2 and summary["clarifications"] == 1
        assert summary["reported_comparisons"]["improved"] == 1
    pair["candidate"]["sources"]["bill.py"] = "0" * 64
    observations.write_text(json.dumps(pair))
    with pytest.raises(SystemExit):
        run(*saved, *report, "--save-session", tmp_path / "stale.save")
    assert not (tmp_path / "stale.save").exists()


def test_cli_session_rejects_ambiguous_modes_and_never_replaces_a_file(native, tmp_path, capsys):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "bill.py").write_text(SOURCE)
    existing = tmp_path / "existing.save"
    existing.write_text("held")
    link = tmp_path / "alias.save"
    link.symlink_to(existing)
    new = tmp_path / "new.save"
    args = ["--root", str(root), "--file", "bill.py", "--instruction", REQUEST]
    for bad in (["--save-session", existing], ["--save-session", link],
                ["--save-session", root / "other.py"], ["--load-session", existing],
                ["--save-session", new, "--prepare"], ["--save-session", new, "--apply"],
                ["--clarify", 0], ["--replay", 0], ["--lesson", 0], ["--prepend"],
                ["--load-session", existing, "--replay", 0],
                ["--load-session", existing, "--record-checks", 0], ["--observations", existing]):
        with pytest.raises(SystemExit):
            cli.main([*args, *map(str, bad)])
        assert not capsys.readouterr().out
    assert not new.exists() and existing.read_text() == "held" and link.is_symlink()
    assert (root / "bill.py").read_text() == SOURCE and not (root / "other.py").exists()


def test_git_search_does_not_escape_into_an_enclosing_checkout(tmp_path):
    _git_snapshot(tmp_path)
    sub = tmp_path / "empty"
    sub.mkdir()
    with pytest.raises(ValueError, match="root"):
        cli.read_commit(sub)


@pytest.mark.parametrize(("ticket", "name", "before", "after"), [
    ("Install Sound_Device only on Linux.", "plugins/requirements.txt",
     "sound-device==1.2\n", 'sound-device==1.2; sys_platform == "linux"\n'),
    ('Mention "roads" after "rivers" when confirming exportMap.', "map.js",
     'function exportMap() { confirm("rivers, parks"); }',
     'function exportMap() { confirm("rivers, roads, parks"); }'),
    ("Accept only explicit true for done in read.", "transport.py",
     "def read(msg):\n    if msg.get('done') is False:\n        return None\n",
     "def read(msg):\n    if msg.get('done') is not True:\n        return None\n"),
])
def test_scoped_effects_lower_to_existing_edit_operations(native, ticket, name, before, after):
    result = coding.discover(ticket, {name: before, "else.py": "counter = 0\n"})
    assert result["status"] == "proposed", result
    assert result["revisions"][0]["updated"] == after
    assert coding.propose(result["instructions"], {name: before})["patch"] == result["patch"]
    assert coding.discover(ticket, {name: after})["status"] == "already_satisfied"


def test_world_retains_search_evidence_and_replays_the_lowered_plan(world, tmp_path):
    from substrate_rs import NodeID

    ticket = "Accept only explicit true for done in read."
    source = "def read(msg):\n    if msg.get('done') is False:\n        return None\n"
    inputs = {"transport.py": source, "other.py": "# read transport\nraise NeverExecuteThis()\n"}
    result = world.discover_code_change(ticket, inputs)
    assert result["status"] == "proposed" and result["instructions"] != ticket
    assert [r["path"] for r in result["revisions"]] == ["transport.py"]
    assert result["revisions"][0]["updated"] == source.replace("is False", "is not True")
    assert inputs["transport.py"] == source
    request = NodeID(result["request_id"])
    search, = world.inner.neighbours(request, "investigates")
    assert world.s.node(search)["attrs"]["corpus_sha256"] == result["corpus_sha256"]
    assert {world.s.node(n)["attrs"]["path"] for n in world.inner.neighbours(request, "suggests")} == {
        lead["path"] for lead in result["leads"]}
    assert result["leads"]
    checkpoint = tmp_path / "search.save"
    world.save(checkpoint)
    assert b"NeverExecuteThis" not in checkpoint.read_bytes()
    restored = type(world).load(checkpoint)
    try:
        replay = restored.replay_code_change(result["request_id"], {"moved.py": source})
        assert replay["status"] == "proposed"
        assert replay["revisions"][0]["path"] == "moved.py"
        assert not restored.inner.neighbours(NodeID(replay["request_id"]), "investigates")
        parent = _observation(result, "before", ["stable"], ["missing"])
        candidate = _observation(result, "after", ["stable", "missing"], [])
        assert restored.record_code_checks(result["request_id"], parent=parent,
                                           candidate=candidate)["status"] == "improved"
        activity = coding.activity(restored)
        assert activity["requests"] == 2 and activity["searches"] == activity["replays"] == 1
        assert activity["reported_comparisons"]["improved"] == activity["without_reported_checks"] == 1
    finally:
        restored.close()


def test_world_search_can_reuse_lessons_but_never_bind_a_lead_by_rank(world, tmp_path):
    lesson, = world.propose_code_change(REQUEST, {"base.py": SOURCE})["lesson_ids"]
    ticket = "Migrate invoice to net pricing in bill."
    inputs = {"bill.py": SOURCE, "elsewhere.py": SOURCE}
    ambiguous = world.discover_code_change(ticket, inputs, instructions=APPLY, lessons=[lesson])
    assert ambiguous["leads"] and ambiguous["status"] == "needs_clarification"
    assert "ambiguous" in ambiguous["reason"]
    assert not ambiguous["patch"] and not ambiguous["revisions"]
    with pytest.raises(ValueError, match="no unique proposal"):
        world.replay_code_change(ambiguous["request_id"], {"bill.py": SOURCE})
    inputs["elsewhere.py"] = "from bill import invoice\n"
    bound = world.discover_code_change(ticket, inputs, instructions=APPLY, lessons=[lesson])
    assert bound["status"] == "proposed" and bound["lesson_ids"] == [lesson]
    assert bound["corpus_sha256"] != ambiguous["corpus_sha256"]
    checkpoint = tmp_path / "search-with-lesson.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        assert len(restored.s.nodes("CodeDemonstration")) == 1
        replay = restored.replay_code_change(bound["request_id"], {"new.py": SOURCE})
        assert replay["revisions"][0]["updated"] == EXPECTED
        assert replay["lesson_ids"] == [lesson]
        assert coding.activity(restored)["searches"] == 2
        assert coding.activity(restored)["clarifications"] == 1
    finally:
        restored.close()


def test_answer_saved_search_reuses_its_guidance_and_lesson_only_on_the_same_corpus(world, tmp_path):
    from contextlib import closing
    from substrate_rs import NodeID

    lesson, = world.propose_code_change(REQUEST, {"base.py": SOURCE})["lesson_ids"]
    sources = {"bill.py": SOURCE, "archive.py": SOURCE}
    first = world.discover_code_change("Use net pricing", sources, instructions=APPLY, lessons=[lesson])
    assert first["status"] == "needs_clarification"
    request = first["request_id"]
    session = tmp_path / "which-bill.save"
    world.save(session)
    with closing(type(world).load(session)) as restored:
        before = coding.activity(restored)
        for changed in ({"bill.py": SOURCE}, {**sources, "archive.py": SOURCE + "\n"}):
            with pytest.raises(ValueError, match="corpus changed"):
                restored.clarify_code_change(request, changed, instructions="In bill.py", prepend=True)
        with pytest.raises(ValueError, match="previous lesson"):
            restored.clarify_code_change(request, sources, instructions=APPLY, lessons=[lesson], prepend=True)
        assert coding.activity(restored) == before
        clarified = restored.clarify_code_change(
            request, dict(reversed(list(sources.items()))), instructions="In bill.py", prepend=True)
        assert clarified["clarifies"] == request
        assert clarified["lesson_ids"] == [lesson]
        revision, = clarified["revisions"]
        assert (revision["path"], revision["updated"]) == ("bill.py", EXPECTED)
        assert len(restored.s.nodes("CodeDemonstration")) == 1
        assert len(restored.s.nodes("CodeClarification")) == 1
        restored.save(session)
    with closing(type(world).load(session)) as restored:
        plan = clarified["request_id"]
        assert restored.inner.has_edge(NodeID(plan), "clarifies", NodeID(request))
        assert restored.replay_code_change(plan, sources)["patch"] == clarified["patch"]
        with pytest.raises(ValueError, match="needs clarification"):
            restored.clarify_code_change(plan, sources, instructions="In bill.py")


def test_clarification_requires_an_owned_search_and_explicit_steps(world):
    from substrate_rs import NodeID

    sources = {"bill.py": SOURCE}
    direct = world.propose_code_change(APPLY, sources)
    with pytest.raises(ValueError, match="repository search"):
        world.clarify_code_change(direct["request_id"], sources, instructions=REQUEST)
    question = world.discover_code_change("Update billing", sources)["request_id"]
    with pytest.raises(ValueError, match="prior explicit instructions"):
        world.clarify_code_change(question, sources, instructions="In bill.py", prepend=True)
    with pytest.raises(ValueError, match="explicit instructions"):
        world.clarify_code_change(question, sources, instructions=" ")
    answer = world.clarify_code_change(question, sources, instructions=REQUEST)
    assert answer["revisions"][0]["updated"] == EXPECTED
    assert answer["clarifies"] == question
    with pytest.raises(ValueError, match="unknown coding request"):
        world.clarify_code_change(answer["lesson_ids"][0], sources, instructions=REQUEST)
    other = world.discover_code_change("Other task", sources)["request_id"]
    search, = world.inner.neighbours(NodeID(other), "investigates")
    world.inner.add_edge_unchecked(NodeID(question), "investigates", search)
    with pytest.raises(ValueError, match="needs clarification"):
        world.clarify_code_change(other, sources, instructions=REQUEST)


def test_invalid_search_cannot_leave_a_partial_request(world):
    lesson, = world.propose_code_change(REQUEST, {"base.py": SOURCE})["lesson_ids"]
    before = coding.activity(world)
    with pytest.raises(ValueError, match="instructions"):
        world.discover_code_change("Find the invoice", {"a.py": SOURCE}, lessons=[lesson])
    with pytest.raises(TypeError, match="ticket"):
        world.discover_code_change(None, {"a.py": SOURCE})
    with pytest.raises(ValueError):
        world.discover_code_change(REQUEST, {"../outside.py": SOURCE})
    assert coding.activity(world) == before and not world.s.nodes("CodeRepositorySearch")


def test_named_workflow_replay_checks_new_competitors_after_restart(world, tmp_path):
    source = "name: Review changes\non:\n  push:\n    paths:\n      - 'lib/**'\n"
    ticket = 'Watch "checks/format.py" on push.'
    other = "name: Compile\njobs:\n  build:\n    name: Review changes\n"
    inputs = {"a.yml": source, "b.yml": other}
    first = world.discover_code_change(ticket, inputs)
    assert first["status"] == "needs_clarification"
    scoped = world.discover_code_change(
        ticket, inputs, instructions='In workflow named "Review changes".\n' + ticket)
    assert scoped["status"] == "proposed"
    checkpoint = tmp_path / "named-workflow.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        replay = restored.replay_code_change(scoped["request_id"], {"moved.yml": source})
        assert replay["revisions"][0]["updated"] == scoped["revisions"][0]["updated"]
        duplicate = restored.replay_code_change(
            scoped["request_id"], {"a.yml": source, "b.yml": "name: Review changes\n"})
        assert duplicate["status"] == "needs_clarification" and not duplicate["patch"]
        assert not duplicate["revisions"]
    finally:
        restored.close()


def test_block_lessons_transfer_by_reference_and_retain_no_unseen_source(world, tmp_path):
    lesson = {
        "language": "python",
        "before": "queue.push(value)",
        "after": "if ready(value):\n    queue.push(value)",
        "also": {"before": "sink.push(record)", "after": "if ready(record):\n    sink.push(record)"},
        "exclude": ["sink.push(None)"],
    }
    instructions = coding.plan_text({"lessons": {"guard": lesson}, "steps": ["Apply guard in send."]})
    source = "def send(event):\n    bus.push(event)\n"
    result = world.propose_code_change(instructions, {"events.py": source})
    assert result["status"] == "proposed"
    origin, = result["lesson_ids"]
    checkpoint = tmp_path / "demo.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        other = {"cache.py": "def cache():\n    channel.push(blob)\n"}
        second = restored.propose_code_change("Apply guard in cache.", other, lessons=[origin])
        assert second["lesson_ids"] == [origin]
        assert second["revisions"][0]["updated"] == (
            "def cache():\n    if ready(blob):\n        channel.push(blob)\n")
        assert "channel.push(blob)" not in json.dumps(second["native_graph"])
        assert len(list(restored.s.nodes("BlockRule"))) == 4
    finally:
        restored.close()


@pytest.mark.parametrize("verb", ["Apply", "Achieve"])
def test_json_plan_preview_review_and_pinned_write(ozagia, tmp_path, capsys, verb):
    path = tmp_path / "prices.py"
    path.write_text(SOURCE)
    plan = tmp_path / "plan.json"
    body = {
        "lessons": {"check": {
            "language": "python", "vary": ["product"],
            "before": "return price(product)",
            "after": "validate(product)\nreturn price(product)",
        }},
        "steps": [f"{verb} check in invoice."],
    }
    plan.write_text(json.dumps(body, indent=2))
    args = ["--root", str(tmp_path), "--file", path.name, "--json", "--plan", str(plan)]
    assert cli.main(args) == 0
    proposal = json.loads(capsys.readouterr().out)
    assert "validate(order)" in proposal["patch"] and path.read_text() == SOURCE
    assert cli.main(args + ["--prepare"]) == 0
    pins = json.loads(capsys.readouterr().out)
    apply = args + ["--apply", "--base-sha256", pins["base_sha256"], "--review", pins["review"]]
    plan.write_text(json.dumps(body).replace("validate", "count"))
    with pytest.raises(SystemExit):
        cli.main(apply)
    assert path.read_text() == SOURCE
    plan.write_text(json.dumps(body))
    assert cli.main(apply) == 0
    assert path.read_text() == proposal["revisions"][0]["updated"]


def test_json_plan_is_unambiguous_and_can_quote_template_literals(native, tmp_path):
    mark = chr(96)
    body = {"language": "javascript", "before": "send(item);",
            "after": f"log({mark}queued ${{item}}{mark});\nsend(item);", "vary": ["item"]}
    plan = {"lessons": {"notify": body}, "steps": ["Apply notify in enqueue."]}
    result = coding.discover("log every enqueue", {"a.js": "function enqueue(event) {\n  send(event);\n}\n"},
                             instructions=coding.plan_text(plan))
    assert result["status"] == "proposed"
    assert f"{mark}queued ${{event}}{mark}" in result["patch"]
    for bad in [{}, {**plan, "unknown": "silent"}, {**plan, "steps": []},
                {**plan, "steps": ["Adapt a.\nAdapt b."]}, {**plan, "lessons": {"a b": {}}}]:
        with pytest.raises(ValueError):
            coding.plan_text(bad)
    for text in ('{"steps":[],"steps":["Adapt b."],"lessons":{}}', " " * 65537):
        path = tmp_path / "lesson.json"
        path.write_text(text)
        with pytest.raises(SystemExit):
            cli.main(["--plan", str(path), "--ticket", "something"])


def test_cli_offers_stable_identifier_choices_before_an_edit(native, tmp_path, capsys):
    source = tmp_path / "queue.py"
    source.write_text("send(opened)\nsend(closed)\n")
    file = tmp_path / "plan.json"
    plan = {"lessons": {"record": {"language": "python", "before": "send(row)",
                                   "after": "log(row)\nsend(row)", "vary": ["row"]}},
            "steps": ["Adapt record."]}
    file.write_text(json.dumps(plan))
    options = ["--root", str(tmp_path), "--file", source.name, "--plan", str(file)]
    assert cli.main(options) == 2
    response = capsys.readouterr()
    assert not response.out
    assert "Line 1  Adapt record where row is opened." in response.err
    assert "Line 2  Adapt record where row is closed." in response.err
    source.write_text("# another line\n" + source.read_text())
    plan["steps"] = ["Adapt record where row is closed."]
    file.write_text(json.dumps(plan))
    assert cli.main(options) == 0
    diff = capsys.readouterr().out
    assert "+log(closed)" in diff and "log(opened)" not in diff
    assert "log" not in source.read_text()


def test_goal_planning_reuses_a_saved_chain_and_rebinds_the_target(world, tmp_path):
    steps = ["Achieve announce in collect."]
    lessons = {
        "announce": {"language": "python", "before": "finish()", "after": "finish(chosen, total)",
                     "inputs": {"chosen": "count.rows", "total": "count.n"}},
        "count": {"language": "python", "before": "rows = fetch()", "vary": ["rows"],
                  "after": "rows = fetch()\nn = len(rows)"},
    }
    request = coding.plan_text({"lessons": lessons, "steps": steps})
    source = "def collect():\n    messages = fetch()\n    finish()\n"
    files = {"a.py": source, "sample.py": "# collect\n", "settings.yaml": "collect: false\n"}
    result = coding.discover("record number of messages collected", files, instructions=request)
    assert result["status"] == "proposed"
    revision, = result["revisions"]
    assert revision["updated"] == source.replace("finish()", "n = len(messages)\n    finish(messages, n)")
    conflict = coding.discover("collect messages", {**files, "other.py": source}, instructions=request)
    assert conflict["status"] == "needs_clarification" and not conflict["revisions"]

    taught = world.propose_code_change(request, {"a.py": source})
    assert taught["patch"] == result["patch"]
    assert len(taught["lesson_ids"]) == 2
    checkpoint = tmp_path / "goals.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        other = {"cache.py": source.replace("collect", "cache").replace("messages", "events")}
        action = "Achieve announce in cache."
        missing = restored.propose_code_change(action, other)
        assert missing["status"] == "needs_clarification" and not missing["patch"]
        changed = restored.propose_code_change(action, other, lessons=list(reversed(taught["lesson_ids"])))
        assert changed["status"] == "proposed"
        assert "finish(events, n)" in changed["patch"]
        assert set(changed["lesson_ids"]) == set(taught["lesson_ids"])
        assert len(list(restored.s.nodes("CodeDemonstration"))) == 2
        assert len(coding.read_lessons(restored, changed["lesson_ids"])) == 2
    finally:
        restored.close()


def test_cli_explains_the_native_order_and_retry_without_changing_the_diff(native, tmp_path, capsys):
    source = "def flush():\n    if live:\n        store()\n"
    (tmp_path / "file.py").write_text(source)
    plan = {
        "lessons": {
            "record": {"language": "python", "before": "store()", "after": "store(mode)",
                       "inputs": {"mode": "flush.mode"}},
            "guard": {"language": "python", "before": "if live:\n    work",
                      "after": "if live and ready:\n    work", "carry": {"work": "block"}},
        },
        "steps": ["Add keyword mode default False to flush.", "Achieve guard and record in flush."],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    args = ["--root", str(tmp_path), "--file", "file.py", "--plan", str(path), "--json"]
    assert cli.main(args) == 0
    preview = capsys.readouterr()
    assert not preview.err
    assert cli.main([*args, "--explain"]) == 0
    shown = capsys.readouterr()
    assert json.loads(shown.out) == json.loads(preview.out)
    assert shown.err.splitlines() == [
        "  1. file.py  Add keyword mode default False to flush.",
        "  2. file.py  Apply record in flush.  [requires 1]",
        "  3. file.py  Apply guard in flush.",
        "  Retried step 2 at position 3 (changed carried body).",
    ]
    assert (tmp_path / "file.py").read_text() == source


def test_cli_explains_fitted_condition_and_world_rebinds_it_after_a_refusal(world, tmp_path, capsys):
    text = "def label():\n    ship(weight)\n"
    (tmp_path / "file.py").write_text(text)
    rows = {"examples": [[4, 1], [6, 0]], "checks": [[7, 0], [0, 1]]}
    lesson = {"language": "python", "before": "ship(x)", "after": "if fits(x):\n    ship(x)",
              "vary": ["x"], "guards": {"fits": rows}}
    plan = {"lessons": {"limit": lesson}, "steps": ["Achieve limit in label."]}
    omitted = world.propose_code_change(coding.plan_text(plan), {"file.py": text})
    assert omitted["status"] == "needs_clarification"
    assert not omitted["patch"] and not omitted["lesson_ids"]
    assert "Should [5] be accepted?" in omitted["reason"]
    assert len(list(world.s.nodes("GuardQuestion"))) == 1
    refused, = world.s.nodes("CodeDemonstration")
    with pytest.raises(ValueError, match="unverified code demonstration"):
        coding.read_lessons(world, [int(refused.value)])

    rows["examples"].append([5, 0])
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    assert cli.main(["--root", str(tmp_path), "--file", "file.py", "--plan", str(path), "--explain"]) == 0
    preview = capsys.readouterr()
    assert preview.err.splitlines() == [
        "  1. file.py  Apply limit in label.",
        "     Inferred fits in the example  x <= 4  [checks passed 2]",
    ]
    assert "if (weight <= 4)" in preview.out
    assert (tmp_path / "file.py").read_text() == text
    taught = world.propose_code_change(coding.plan_text(plan), {"file.py": text})
    assert len(taught["lesson_ids"]) == 1
    again = world.propose_code_change("Achieve limit in label.", {"other.py": text.replace("weight", "length")},
                                       lessons=taught["lesson_ids"])
    assert again["status"] == "proposed" and "if (length <= 4)" in again["patch"]
    assert again["lesson_ids"] == taught["lesson_ids"]
    assert {int(n.value) for n in world.s.nodes("CodeDemonstration")} == {
        int(refused.value), *taught["lesson_ids"]}


def test_whole_plan_reuse_after_restart_resolves_new_operands_and_keeps_assessments_separate(world, tmp_path):
    change = world.propose_code_change(REQUEST, {"bill.py": SOURCE})
    key = change["request_id"]
    before = _observation(change, "before", ["kept"], ["repaired"])
    after = _observation(change, "after", ["kept", "repaired"], [])
    world.record_code_checks(key, parent=before, candidate=after)
    checkpoint = tmp_path / "repeat.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        renamed = SOURCE.replace("order", "package")
        files = {"shipping.py": renamed}
        again = restored.replay_code_change(key, files)
        assert again["request_id"] != key == again["replayed_from"]
        assert files["shipping.py"] == renamed
        assert again["revisions"][0]["updated"] == renamed.replace("price", "cost")
        assert change["lesson_ids"] == again["lesson_ids"]
        request, proposal = coding._request_proposal(restored, again["request_id"])
        assert not list(restored.inner.neighbours(proposal, "assessed_by"))
        assert restored.s.node(proposal)["attrs"]["behavioral_checks"] == "unmeasured"
        assert restored.s.node(request)["attrs"]["instructions"] == ""
        assert [int(n.value) for n in restored.inner.neighbours(request, "replays")] == [key]
        with pytest.raises(ValueError):
            restored.record_code_checks(again["request_id"], parent=before, candidate=after)
        assert len(list(restored.s.nodes("CodeBehaviorComparison"))) == 1
        third = restored.replay_code_change(again["request_id"], {"another.py": SOURCE})
        assert third["replayed_from"] == key
        assert third["revisions"][0]["updated"] == EXPECTED
        assert len(list(restored.s.nodes("CodeDemonstration"))) == 1
        for text, status in [(EXPECTED, "already_satisfied"), (SOURCE + SOURCE, "needs_clarification")]:
            result = restored.replay_code_change(key, {"other.py": text})
            assert result["status"] == status and not result["patch"] and not result["lesson_ids"]
            with pytest.raises(ValueError):
                restored.replay_code_change(result["request_id"], files)
    finally:
        restored.close()


def test_whole_plan_can_combine_local_and_ordered_reused_demonstrations(world):
    steps = "Apply charge in invoice.\nApply vat in invoice."
    first = TEACH + "\nTeach vat from `tax(x)` to `duty(x)` varying x.\n" + steps
    source = SOURCE.replace("price(order)", "tax(order) + price(order)")
    result = world.propose_code_change(first, {"bill.py": source})
    assert len(result["lesson_ids"]) == 2
    extra = "Teach shipping from `ship(j)` to `deliver(j)` varying j."
    more = source.replace("tax(order)", "ship(order) + tax(order)")
    supplied = list(reversed(result["lesson_ids"]))
    next_request = world.propose_code_change(extra + "\n" + steps + "\nApply shipping in invoice.",
                                             {"new.py": more}, lessons=supplied)
    assert len(next_request["lesson_ids"]) == 3
    again = world.replay_code_change(next_request["request_id"], {"other.py": more.replace("order", "item")})
    assert "deliver(item) + duty(item) + cost(item)" in again["patch"]
    assert sorted(again["lesson_ids"]) == sorted(next_request["lesson_ids"])
    assert len(list(world.s.nodes("CodeDemonstration"))) == 3
    request, _ = coding._request_proposal(world, next_request["request_id"])
    world.inner.set_attr(request, "lesson_order", json.dumps(result["lesson_ids"]))
    with pytest.raises(ValueError, match="changed plan instructions"):
        world.replay_code_change(next_request["request_id"], {"other.py": more})


def test_whole_plan_rejects_unverified_or_modified_instructions_without_side_effects(world):
    source = {"bill.py": SOURCE}
    before = world.propose_code_change(REQUEST, source)
    request, proposal = coding._request_proposal(world, before["request_id"])
    for key in (True, -1, 2**32, "1", int(proposal.value), before["lesson_ids"][0]):
        with pytest.raises(ValueError):
            world.replay_code_change(key, source)
    world.inner.set_attr(request, "instructions", REQUEST.replace("invoice", "borrow"))
    with pytest.raises(ValueError, match="changed plan instructions"):
        world.replay_code_change(before["request_id"], source)
    world.inner.set_attr(request, "instructions", REQUEST)
    world.inner.set_attr(proposal, "plan_sha256", "")
    with pytest.raises(ValueError, match="no reusable whole plan"):
        world.replay_code_change(before["request_id"], source)
    assert len(list(world.s.nodes("CodeChangeRequest"))) == 1
    assert coding.read_lessons(world, before["lesson_ids"])[0][1] == TEACH


def test_complete_plan_without_lessons_is_rechecked_and_never_reuses_an_unfinished_lesson(world):
    single = "Require explicit true for ok in review."
    plain = {"check.py": "def review(row):\n    if row.get('ok') is False: return False\n    return True\n"}
    proposed = world.propose_code_change(single, plain)
    assert proposed["status"] == "proposed" and not proposed["lesson_ids"]
    replay = world.replay_code_change(proposed["request_id"], {"prior.py": plain["check.py"].replace("row", "record")})
    assert replay["status"] == "proposed" and "record.get('ok') is not True" in replay["patch"]
    pair = REQUEST + "\nTeach vat from `tax(x)` to `duty(x)` varying x.\nApply vat in invoice."
    partial = world.propose_code_change(pair, {"bill.py": SOURCE.replace("price(order)", "price(order) + duty(order)")})
    assert partial["status"] == "proposed" and len(partial["lesson_ids"]) == 1
    with pytest.raises(ValueError, match="no reusable whole plan"):
        world.replay_code_change(partial["request_id"], {"bill.py": SOURCE})


def test_code_self_account_reads_only_bound_reported_comparisons(world, tmp_path, monkeypatch):
    from domains import reflective_faculty as rf
    # This is also the path for a conversation-only boot or a fresh restart.
    monkeypatch.delitem(rf._DISPATCH, "code_capabilities", raising=False)
    edit = world.propose_code_change(REQUEST, {"bill.py": SOURCE})
    world.propose_code_change("Unclear change", {"unknown.py": SOURCE})
    parent = _observation(edit, "before", ["passing"], ["private-test-name"])
    candidate = _observation(edit, "after", ["passing", "private-test-name"], [])
    comparison = world.record_code_checks(edit["request_id"], parent=parent, candidate=candidate)
    assert comparison["status"] == "improved"
    world.replay_code_change(edit["request_id"], {"other.py": SOURCE})
    world.replay_code_change(edit["request_id"], {"other.py": EXPECTED})
    world.s.add_node("CodeProposal", {"structural_checks": "satisfied"})
    world.s.add_node("CodeCheckOutcome", {"status": "improved"})

    def check(agent):
        reply = rf.reflect("code_capabilities", None, agent)
        stats = reply["report"]["repository_coding"]
        assert stats == {
            "requests": 4, "searches": 0, "replays": 2, "clarifications": 1, "proposals": 2,
            "already_satisfied": 1, "without_reported_checks": 1,
            "reported_comparisons": {"improved": 1, "regressed": 0,
                                     "incomplete": 0, "preservation_only": 0},
        }
        assert "caller-reported" in reply["note"]
        assert "private-test-name" not in str(reply) and "bill.py" not in str(reply)
        assert "only the starter" not in reply["note"]
    check(world)
    checkpoint = tmp_path / "reported.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        check(restored.s)
        node, = restored.s.nodes("CodeBehaviorComparison")
        restored.inner.set_attr(node, "patch_sha256", "mismatch")
        report = rf.reflect("code_capabilities", None, restored)["report"]["repository_coding"]
        assert report["without_reported_checks"] == 2
        assert not any(report["reported_comparisons"].values())
    finally:
        restored.close()


def test_file_scope_survives_world_lesson_reuse_and_refuses_a_nested_lookalike(world, tmp_path):
    request = coding.plan_text({
        "lessons": {"setup": {"language": "python", "scope": "top_level",
                              "before": "start()", "after": "if enabled:\n    start()"}},
        "steps": ["Achieve setup."],
    })
    result = world.propose_code_change(request, {"config.py": "start()\n"})
    assert result["status"] == "proposed"
    lesson, = result["lesson_ids"]
    snapshot = tmp_path / "scoped.save"
    world.save(snapshot)
    restored = type(world).load(snapshot)
    try:
        nested = "def restart():\n    start()\n"
        for text, status in [
            (nested, "needs_clarification"),
            ("start()\n" + nested, "proposed"),
            ("if enabled:\n    start()\n" + nested, "already_satisfied"),
        ]:
            reply = restored.propose_code_change("Achieve setup.", {"other.py": text},
                                                 lessons=[lesson])
            assert reply["status"] == status
            if status == "proposed":
                assert reply["revisions"][0]["updated"] == "if enabled:\n    start()\n" + nested
            else:
                assert not reply["patch"]
        rules = [restored.s.node(n)["attrs"] for n in restored.s.nodes("BlockRule")]
        assert rules and all(r["scope"] == "top_level" for r in rules)
    finally:
        restored.close()


def test_counter_and_optional_reader_replay_after_restart(world, tmp_path):
    import sys

    original = """class Depth:
    def __init__(self):
        self.balance = 0

    def adjust(self, amount):
        self.balance -= amount
        self.balance += 1

    def clear(self):
        self.balance = 0

class Window:
    def __init__(self):
        self.depth = None

    def open(self):
        self.depth = Depth()

    def amount(self):
        return self.depth.balance if self.depth is not None else None
"""
    instructions = (
        "Track minimum of balance after -= as low in Depth.\n"
        "Report low of optional depth as floor after amount in Window."
    )
    sources = {"dashboard.py": original, "other.py": "class Window:\n    pass\n"}
    task = "Record the largest deficit and report it when a window is open."
    conflict = world.discover_code_change(task, {**sources, "copy.py": original},
                                         instructions=instructions)
    assert conflict["status"] == "needs_clarification" and not conflict["patch"]
    proposal = world.discover_code_change(task, sources, instructions=instructions)
    assert proposal["status"] == "proposed", proposal
    revision, = proposal["revisions"]
    assert revision["path"] == "dashboard.py"
    # Only the local fixture runs here. Sample between the decrement and increment.
    checks = """
a, b = Window(), Window()
assert a.floor() is None
a.open()
b.open()
assert a.floor() == b.floor() == 0
a.depth.adjust(7)
assert (a.amount(), a.floor(), b.floor()) == (-6, -7, 0)
a.depth.clear()
assert a.amount() == 0 and a.floor() == -7
a.open()
assert a.floor() == 0
"""
    subprocess.run([sys.executable, "-I", "-c", revision["updated"] + checks],
                   timeout=10, check=True, cwd=tmp_path)
    checkpoint = tmp_path / "counter.save"
    world.save(checkpoint)
    restored = type(world).load(checkpoint)
    try:
        for kind in ("CodeCounterMeasurement", "CodeOptionalAccessor"):
            events = [restored.s.node(n)["attrs"] for n in restored.s.nodes(kind)]
            assert sorted(ev["state"] for ev in events) == ["absent", "present"]
        recovered = restored.replay_code_change(
            proposal["request_id"], {"dashboard.py": original})
        assert recovered["patch"] == proposal["patch"]
    finally:
        restored.close()


def test_regression_plan_uses_a_reviewed_addition_and_real_fixture(ozagia, tmp_path, capsys):
    from domains.repository_checks import unittest_checks
    path = tmp_path / "test_stock.py"
    code = """import unittest
from dataclasses import dataclass, replace

@dataclass
class Count:
    remaining: int

class Stock(unittest.TestCase):
    def setUp(self):
        self.bins = {"red": Count(4)}
        self.key = "red"

    def retrieve(self, key):
        return self.bins[key]

    def test_initial(self):
        self.assertEqual(self.retrieve(self.key).remaining, 4)
"""
    path.write_text(code)
    step = {"regression": "test_after_purchase", "in": "Stock", "using": {
        "given": [{"mapping": "bins", "key": "red", "fields": {"remaining": 2}}],
        "checks": [{"method": "retrieve", "args": [{"fixture": "key"}], "expect": {"remaining": 2}}],
    }}
    plan = {"lessons": {}, "steps": [step]}
    request = coding.plan_text(plan)
    discovery = coding.discover("Subtract a purchase.", {path.name: code, "stock.py": "stock = []\n"},
                                instructions=request)
    assert discovery["status"] == "proposed" and "+    def test_after_purchase" in discovery["patch"]
    assert any(n["type"] == "CodeTestExpectation" for n in discovery["native_graph"]["nodes"])
    conflict = coding.discover("Purchase.", {path.name: code, "sibling_test.py": code}, instructions=request)
    assert conflict["status"] == "needs_clarification" and not conflict["patch"]
    for invalid in ({**step, "in": "Unknown\nIn other.py"}, {**step, "other": True}, {"regression": "test_only"}):
        with pytest.raises(ValueError):
            coding.plan_text({"lessons": {}, "steps": [invalid]})
    spec = tmp_path / "plan.json"
    spec.write_text(json.dumps(plan))
    args = ["--root", str(tmp_path), "--file", path.name, "--json", "--plan", str(spec)]
    assert cli.main(args + ["--prepare"]) == 0
    review = json.loads(capsys.readouterr().out)
    assert path.read_text() == code
    apply = args + ["--apply", "--base-sha256", review["base_sha256"], "--review", review["review"]]
    spec.write_text(json.dumps(plan).replace('"remaining": 2', '"remaining": 1'))
    with pytest.raises(SystemExit):
        cli.main(apply)
    assert path.read_text() == code
    spec.write_text(json.dumps(plan))
    assert cli.main(apply) == 0
    revised = path.read_text()
    assert revised == discovery["revisions"][0]["updated"]
    assert coding.propose(request, {path.name: revised})["status"] == "already_satisfied"
    names = ["test_stock.Stock.test_initial", "test_stock.Stock.test_after_purchase"]
    with unittest_checks({path.name: revised}, names) as observer:
        assert sorted(observer.measure()["passed"]) == sorted(names)


def test_static_html_snapshot_and_review_preserve_other_markup(ozagia, tmp_path, capsys):
    _git_snapshot(tmp_path)
    page = tmp_path / "index.html"
    original = "<!doctype html>\r\n<p id='note'>Frais</p>\r\n<button id='edit'>Éditer</button>\r\n".encode()
    page.write_bytes(original)
    subprocess.run(["git", "add", "index.html"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.org",
                    "commit", "-qm", "add page"], cwd=tmp_path, check=True)
    task = "Label button edit from Éditer to Modifier with help aide `Avant < après`."
    _, files, _ = cli.read_commit(tmp_path, include_html=True)
    assert files["index.html"].encode() == original
    assert "index.html" not in cli.read_commit(tmp_path)[1]
    result = coding.discover("Explain editing.", files, instructions=task)
    assert result["status"] == "proposed"
    assert len(result["revisions"]) == 1
    assert cli.main(["--root", str(tmp_path), "--ticket", "Explain editing.",
                     "--instruction", task, "--json"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["patch"] == result["patch"]
    assert preview["corpus_sha256"] == result["corpus_sha256"]
    prepared = cli.reviewed_edit(tmp_path, page.name, task)
    assert not prepared["applied"] and page.read_bytes() == original
    applied = cli.reviewed_edit(tmp_path, page.name, task, base_sha256=prepared["base_sha256"],
                                review=prepared["review"], apply=True)
    assert applied["verified"] and (tmp_path / applied["backup"]).read_bytes() == original
    assert page.read_bytes() == result["revisions"][0]["updated"].encode()
    assert b"<p id='note'>Frais</p>\r\n" in page.read_bytes()
    assert "Avant &lt; après" in page.read_text()
