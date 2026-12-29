"""A failing test can inherit cached work from a passing control."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_pytest import pytest_checks

pytestmark = pytest.mark.skipif(
    not coding._ENGINE.is_file() or not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
    reason="requires native editor, bubblewrap and system Python",
)

CODE = """cache = None


def qualifies(age):
    return age > 3


def allowed(age):
    global cache
    if cache is None:
        cache = tuple(qualifies(i) for i in range(8))
    return cache[age]
"""
FILES = {"src/demo.py": CODE}
CHECKS = """from demo import allowed


def test_others():
    assert allowed(4) and not allowed(2)


def test_equal():
    assert allowed(3)
"""
REQUEST = "Fix the inclusive age boundary for qualifies."


def attrs(result, kind):
    return [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == kind]


class Recorder:
    def __init__(self, checks, alter=None):
        self.checks = checks
        self.calls = []
        self.alter = alter

    def __getattr__(self, name):
        return getattr(self.checks, name)

    def __call__(self, probe):
        report = self.checks(probe)
        self.calls.append((probe, report))
        if self.alter:
            self.alter(probe, report)
        return report


def run(tmp_path, inputs=CHECKS, alter=None, budget=8):
    file = tmp_path / "test_cache.py"
    file.write_text(inputs)
    with pytest_checks(FILES, [file], python_root="src", failures_first=True) as checks:
        observer = Recorder(checks, alter)
        result = coding.repair(REQUEST, FILES, checks=observer, budget=budget)
        assert len(observer.calls) == result["trials"] + 1
        return result, observer.calls


def test_failures_first_reaches_cached_work_and_confirms_in_both_orders(tmp_path, capsys):
    from scripts.ocelot_code import explain

    result, calls = run(tmp_path)
    assert result["status"] == "proposed", result["reason"]
    assert result["public_checks"] == "improved_twice"
    revision, = result["revisions"]
    assert revision["updated"] == CODE.replace("> 3", ">= 3")
    (parent, before), (repeat, after) = calls[:2]
    assert parent["phase"] == "parent" and "first" not in parent
    assert repeat["phase"] == "failures_first" and repeat["first"] == before["failed"]
    assert after["execution_order"] == before["failed"] + before["passed"]
    assert after["diagnostics"] == before["diagnostics"]

    def failing_lines(reading):
        return {line for t in reading["traces"] if t["check"] in reading["failed"] for line in t["lines"]}

    assert 5 in failing_lines(after) - failing_lines(before)
    assert any(p["phase"] == "candidate" and "first" not in p and p["revision"] == revision for p, _ in calls)
    confirmation, = [(p, r) for p, r in calls if p["phase"] == "confirmation"]
    assert confirmation[0]["revision"] == revision
    assert confirmation[1]["execution_order"] == after["execution_order"]
    evidence, = attrs(result, "CodeFailureOrder")
    assert evidence["status"] == "repeated"
    assert int(evidence["additional_lines"]) == len(failing_lines(after) - failing_lines(before))
    assert any(edge["type"] == "repeats_order" for edge in result["native_graph"]["edges"])
    explain(result["native_graph"])
    assert "Failures first" in capsys.readouterr().err


@pytest.mark.parametrize("effect,control", [
    ("assert not state", "assert state"),  # The original failure disappears.
    ("state.clear()\n    assert False", "assert not state"),  # A passing check breaks.
    ("assert False, len(state)", "assert state"),  # Same outcome, different failure.
])
def test_do_not_combine_order_dependent_outcomes(tmp_path, effect, control):
    inputs = f"""state = []


def test_set():
    state.append('prepared')


def test_observe():
    {effect}


def test_check():
    {control}
"""
    result, calls = run(tmp_path, inputs)
    assert len(calls) == 2
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert "test isolation" in result["reason"]
    assert not attrs(result, "CodeRepairCandidate")
    receipt, = attrs(result, "CodeFailureOrder")
    assert receipt["status"] == "changed"


@pytest.mark.parametrize("phase,change", [
    ("parent", "unexpected"),
    ("failures_first", "omit"),
    ("failures_first", "drop"),
    ("failures_first", "duplicate"),
    ("failures_first", "swap"),
    ("confirmation", "swap"),
])
def test_require_an_exact_reordered_inventory(tmp_path, phase, change):
    def alter(probe, report):
        if probe["phase"] != phase:
            return
        if change == "unexpected":
            report["execution_order"] = report["passed"] + report["failed"]
        elif change == "omit":
            del report["execution_order"]
        elif change == "drop":
            report["execution_order"].pop()
        elif change == "duplicate":
            report["execution_order"][-1] = report["execution_order"][0]
        else:
            report["execution_order"].reverse()

    result, _ = run(tmp_path, alter=alter)
    assert "order" in result["reason"] and not result["patch"]


def test_reordered_confirmation_must_also_pass(tmp_path):
    def alter(probe, report):
        if probe["phase"] == "confirmation":
            report["failed"].append(report["passed"].pop(0))

    result, _ = run(tmp_path, alter=alter)
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert "changed on confirmation" in result["reason"]


def test_trial_count_and_reordered_snapshot_are_checked(tmp_path):
    def alter(probe, report):
        if probe["phase"] == "failures_first":
            report["snapshot_sha256"] = "0" * 64

    result, calls = run(tmp_path, alter=alter)
    assert "source" in result["reason"] and not result["patch"]
    assert len(calls) == 2
    with pytest.raises(ValueError, match="at least three trials"):
        run(tmp_path, budget=2)


def test_normal_pytest_does_not_implicitly_change_order(tmp_path):
    file = tmp_path / "test_cache.py"
    file.write_text(CHECKS)
    with pytest_checks(FILES, [file], python_root="src") as checks:
        ordinary = checks.suite_sha256
        assert "execution_order" not in checks.measure()
        with pytest.raises(ValueError, match="support reordering"):
            checks(dict(corpus_sha256=checks.corpus, suite_sha256=ordinary,
                        token="test", revision=None, phase="failures_first", first=[]))
    with pytest_checks(FILES, [file], python_root="src", failures_first=True) as checks:
        assert checks.suite_sha256 != ordinary
        result = checks.measure()
        failed, = result["failed"]
        for invalid in ([], [failed, failed], ["missing"], [1], failed):
            with pytest.raises(ValueError, match="distinct earlier checks"):
                checks.measure(trace=True, first=invalid)
        with pytest.raises(ValueError, match="full pytest"):
            checks(dict(corpus_sha256=checks.corpus, suite_sha256=checks.suite_sha256,
                        token="test", revision=None, phase="candidate", first=[failed]))
    with pytest.raises(ValueError, match="separate"):
        with pytest_checks(FILES, [file], python_root="src", failures_first=True, conditions=True):
            pytest.fail("unexpectedly combined modes")


def test_cli_opt_in_uses_the_pinned_parent(tmp_path, capsys):
    import json
    import subprocess
    from scripts import ocelot_code

    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    source = repo / "src/demo.py"
    source.write_text(CODE)
    file = tmp_path / "test_demo.py"
    file.write_text(CHECKS)
    for args in (["init", "-q"], ["add", "src/demo.py"],
                 ["-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
                  "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", repo, *args], check=True)
    source.write_text("# working copy\n")
    base = ["--root", str(repo), "--python-root", "src", "--ticket", REQUEST, "--repair",
            "--repair-failures-first", "--json"]
    for flags in ([], ["--repair-suite", str(file)], ["--repair-pytest", str(file), "--repair-conditions"],
                  ["--repair-pytest", str(file), "--trial-budget", "2"]):
        with pytest.raises(SystemExit) as exc:
            ocelot_code.main([*base, *flags])
        assert exc.value.code == 2
    capsys.readouterr()
    assert ocelot_code.main([*base, "--repair-pytest", str(file), "--trial-budget", "8"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["revisions"][0]["updated"] == CODE.replace("> 3", ">= 3")
    assert attrs(result, "CodeFailureOrder")
    assert source.read_text() == "# working copy\n"


PATTERN = r'''import re
from functools import cache


@cache
def rule():
    suffix = r"[;,]\S+\Z"
    return re.compile(suffix)


def accepted(text):
    return bool(rule().fullmatch(text))
'''
SEPARATOR = """from demo import accepted


def test_existing():
    assert accepted(';section')
    assert accepted(',Name')
    assert not accepted('@')
    assert not accepted('!unknown')
    assert not accepted(',two words')


def test_new():
    assert accepted('@part')
"""
SUFFIX = "Allow '@' to introduce a section suffix."
ASSEMBLED = PATTERN.replace("def rule()", "def rule(base='')").replace(
    "    return re.compile(suffix)",
    '    if base:\n        parts = (base, suffix)\n    else:\n        parts = (r"^", suffix)\n'
    '    return re.compile("".join(parts), re.IGNORECASE)',
)


def attempt(tmp_path, source, *, reorder=True):
    file = tmp_path / "test_format.py"
    file.write_text(SEPARATOR)
    with pytest_checks({"src/demo.py": source}, [file], python_root="src", failures_first=reorder) as checks:
        return coding.repair(SUFFIX, {"src/demo.py": source}, checks=checks, budget=6)


@pytest.mark.parametrize("source", [PATTERN, ASSEMBLED])
def test_only_expand_an_executed_and_explicitly_requested_suffix(tmp_path, source):
    ordinary = attempt(tmp_path, source, reorder=False)
    assert not any(n["operation"] == "extend_suffix_delimiters" for n in attrs(ordinary, "CodeRepairCandidate"))
    answer = attempt(tmp_path, source)
    assert answer["status"] == "proposed", answer["reason"]
    assert answer["revisions"][0]["updated"] == source.replace("[;,]", "[;,@]")
    assert any(n["rule"] == "extend_suffix_delimiters" for n in attrs(answer, "CodeRepairInvariant"))


@pytest.mark.parametrize("before,after", [
    ("(base, suffix)", "(base, other)"),
    ("(base, suffix)", "(suffix, base)"),
    ("parts = (base, suffix)", "parts = (base, suffix)\n        parts += (base,)"),
    ("re.IGNORECASE", "re.VERBOSE"),
    ("@cache", "import re as rx\nre = rx\n\n@cache"),
])
def test_require_an_unambiguous_path_to_compilation(tmp_path, before, after):
    answer = attempt(tmp_path, ASSEMBLED.replace(before, after))
    assert not any(n["operation"] == "extend_suffix_delimiters" for n in attrs(answer, "CodeRepairCandidate"))


def test_addresses_in_explanations_can_change_but_frames_cannot(tmp_path, capsys):
    from scripts.ocelot_code import explain

    def relocate(probe, report):
        if probe["phase"] not in ("parent", "failures_first"):
            return
        name, = report["failed"]
        address = "0x7f3da40f6060" if probe["phase"] == "parent" else "0x7fd4e2716060"
        report["diagnostics"][name] = (
            f"AssertionError: assert False\n +  where False = <function allowed at {address}>(3)"
            f"\n +    where <function allowed at {address}> = demo.allowed"
        )

    answer, _ = run(tmp_path, alter=relocate)
    assert answer["status"] == "proposed"
    assert attrs(answer, "CodeFailureOrder")[0]["relocated_messages"] == "1"
    explain(answer["native_graph"])
    assert "Only object addresses changed in 1 pytest failure" in capsys.readouterr().err

    def move_frame(probe, report):
        relocate(probe, report)
        if probe["phase"] == "failures_first":
            t = next(t for t in report["traces"] if t["check"] in report["failed"])
            t["frames"] = [5]

    answer, calls = run(tmp_path, alter=move_frame)
    assert len(calls) == 2 and "test isolation" in answer["reason"]
