"""Compare the same two taught edits on deliberate faults in five pinned Python modules."""
import argparse
import ast
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
import json
import keyword
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from .record_functions import TRACE_PLUGIN
from .repair.fixtures import write
from .run import digest, environment, execute, git, require, unpack


@dataclass(frozen=True)
class Project:
    commit: str
    module: str
    tests: str
    library: str
    support: tuple


PROJECTS = {
    "ozma": Project("da1aafca3ea072a372aea0c44c4f9b3bc1e7163e", "controller/display_ir.py",
                    "tests/unit/controller/test_display_ir.py", "controller",
                    ("controller/display_protocol.py", "controller/shaders_modifiers.py",
                     "controller/proto_gen", "tests/fixtures/display_ir")),
    "ozmaos": Project("79a23f6cc4f7800079b5ab4be22eba131f2309a5", "scripts/validate-build-family-matrix.py",
                      "scripts/test_validate_build_family_matrix.py", "scripts",
                      ("docs/build-families/matrix.json", "docs/work-ledger.json", "sdk/c-abi/include/ozmaos_sdk.h")),
    "ozma-sdk": Project("f2a1d5615802fe67c6188db119092d7d4c4ddb9c", "python/ozma_sdk/ozmapack_layout_comparison.py",
                        "conformance/suites/python/test_ozmapack_layout_comparison.py", "python",
                        ("python/ozma_sdk", "conformance/suites/python/test_ozmapack_layouts.py")),
    "ozmastudio": Project("ad76155ce4cff44302fac5e2946ccce6b2e59b67", "tools/endurance_report.py",
                          "tools/test_endurance_report.py", "tools",
                          ("tools/qualify_endurance.py", "tools/test_qualify_endurance.py")),
    "ozagia": Project("1b954697225837a25aee27239e46eceafc8d1e99", "src/ozagia/eval/compare.py",
                      "tests/test_eval_compare.py", "src", ("src/ozagia",)),
}
SCHEMA = "549db9beb5949d2d99e502ddca838de88d7c43fd"


@dataclass(frozen=True)
class Site:
    kind: str
    receiver: str
    word: str
    line: int
    column: int
    start: int

    def end(self):
        return self.start + len(self.word)


def reads(raw):
    """Eligible reads for constructing faults and checking what can be executed."""
    tree = ast.parse(raw)
    parents = {child: n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}
    lines = raw.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Attribute, ast.Subscript)) or not isinstance(node.ctx, ast.Load):
            continue
        parent = parents[node]
        if (not isinstance(node.value, ast.Name) or node.lineno != node.end_lineno
                or isinstance(parent, ast.Call) and parent.func is node):
            continue
        if isinstance(node, ast.Attribute):
            kind, word = "attribute", node.attr
            start = offsets[node.lineno - 1] + node.end_col_offset - len(word)
        else:
            key = node.slice
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                continue
            kind, word = "index", key.value
            start = offsets[node.lineno - 1] + key.col_offset + 1
            if raw[start-1:start+len(word)+1] not in ((q + word + q).encode() for q in ("'", '"')):
                continue
        obj = node.value.id
        if all(re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,127}", s) and not s.startswith("__")
               and not keyword.iskeyword(s) for s in (obj, word)):
            require(raw[start:start+len(word)] == word.encode(), "word offset mismatch")
            yield Site(kind, obj, word, node.lineno, node.col_offset, start)


def sample(project, raw):
    counts = defaultdict(Counter)
    sites = list(reads(raw))
    for site in sites:
        counts[site.kind, site.receiver][site.word] += 1
    choices = {}
    for site in sites:
        terms = counts[site.kind, site.receiver]
        if terms[site.word] < 2 or not 2 <= len(terms) <= 5:
            continue
        for substitute in sorted(terms.keys() - {site.word}):
            label = f"{project.commit} {project.module} {site.line} {site.column} {substitute}"
            choices[digest(label.encode())] = site, substitute
    kept = set()
    for key, (site, substitute) in sorted(choices.items()):
        identity = site.kind, site.receiver, site.word
        if identity not in kept:
            yield dict(id=key, kind=site.kind, receiver=site.receiver, word=site.word, wrong=substitute,
                       line=site.line, column=site.column, start=site.start)
            kept.add(identity)
            if len(kept) == 4:
                break


def snapshot(siblings, name, project):
    raw = git(siblings / name, "cat-file", "blob", f"{project.commit}:{project.module}")
    return raw, list(sample(project, raw))


def damage(raw, case):
    start = case["start"]
    return raw[:start] + case["wrong"].encode() + raw[start+len(case["word"]):]



# unittest may deliver an exception only while pytest is assembling the report.
# There can be several reports for subtests. Keep one observation per method.
FRAME_PLUGIN = """import json
from pathlib import Path
import sys
import pytest
from line_observer import Trace

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    event = item.field_trace = Trace(Path.cwd())
    prior = sys.gettrace()
    try:
        sys.settrace(event)
        yield
    finally:
        sys.settrace(prior)

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    yield
    if call.when == "call" and call.excinfo:
        exc = call.excinfo
        item.field_trace.traceback((exc.type, exc.value, exc.value.__traceback__))
    if call.when == "teardown":
        with Path(__file__).with_name("trace.jsonl").open("a") as handle:
            print(json.dumps(item.field_trace.records(item.name)), file=handle)
"""


def stage(siblings, name, project, root, *, require_frame=False):
    """A disposable copy of the inspected suite with a fixed import path."""
    root.mkdir()
    files = [project.module, project.tests, *project.support]
    unpack(siblings / name, root, project.commit, files)
    if name == "ozma":
        ref = git(siblings / name, "rev-parse", f"{project.commit}:sdk").decode().strip()
        require(ref == SCHEMA, "unexpected schema revision")
        unpack(siblings / "ozma-sdk", root / "sdk", SCHEMA, ["spec/schemas/display"])
    (root / "observe.py").write_text(FRAME_PLUGIN if require_frame else TRACE_PLUGIN)
    observer = Path(__file__).resolve().parents[2] / "scripts" / "ocelot_unittest.py"
    if require_frame:
        shutil.copyfile(observer, root / observer.name)
        observer = observer.with_name("ocelot_positions.py")
    shutil.copyfile(observer, root / "line_observer.py")


def run_suite(root, project, source, *, trace=False):
    with TemporaryDirectory() as tmp:
        copy = Path(tmp)
        shutil.copytree(root, copy, dirs_exist_ok=True)
        (copy / project.module).write_bytes(source)
        env = environment(copy)
        env.update(PYTHONPATH=str(copy / project.library), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--noconftest",
               "--tb=short", "--junitxml", "report.xml"]
        if trace:
            cmd += ["-p", "observe"]
        status, log = execute(copy, env, [*cmd, project.tests], allow_failure=True)
        require(status in (0, 1), log[-600:])
        cases = list(ElementTree.parse(copy / "report.xml").iter("testcase"))
        names = [c.get("name") for c in cases]
        require(names and len(set(names)) == len(names)
                and all(c.find("error") is None and c.find("skipped") is None for c in cases), log[-600:])
        failed = sorted(c.get("name") for c in cases if c.find("failure") is not None)
        require(bool(status) == bool(failed), "contradictory test report")
        events = []
        if trace:
            records = (copy / "trace.jsonl").read_text().splitlines()
            require(len(records) == len(cases), "missing coverage records")
            events = [row for line in records for row in json.loads(line) if row["path"] == project.module]
        return dict(suite_sha256=digest(f"{project.commit} {project.tests}".encode()),
                    sources={project.module: digest(source)}, passed=sorted(set(names) - set(failed)), failed=failed), events


def control(root, project, original):
    report, _ = run_suite(root, project, original)
    observed, traces = run_suite(root, project, original, trace=True)
    require(observed == report and not report["failed"], f"{project.module} failed baseline {report['failed']}")
    return dict(passed=len(report["passed"]), names=digest(json.dumps(report["passed"]).encode()),
                observed=len(traces), sha256=digest(original))


def permitted(source, candidate, kind, receiver):
    """Only run the submitted bytes if one or two existing reads changed together."""
    if source == candidate:
        return True
    before = list(reads(source))
    after = list(reads(candidate))
    if len(before) != len(after):
        return False
    changes = [(s, t) for s, t in zip(before, after) if s.word != t.word]
    if not 1 <= len(changes) <= 2 or len({(s.word, t.word) for s, t in changes}) != 1:
        return False
    if receiver is None:
        receiver = changes[0][0].receiver
    if kind is None:
        kind = changes[0][0].kind
    seen = {s.word for s in before if (s.kind, s.receiver) == (kind, receiver)}
    result = source
    for s, t in sorted(changes, key=lambda pair: -pair[0].start):
        if (s.kind, s.receiver) != (kind, receiver) or t.word not in seen:
            return False
        result = result[:s.start] + t.word.encode() + result[s.end():]
    return result == candidate


def phrase(kind, obj, old, new):
    return f"read {obj} {old} as {new}" if kind == "index" else f"choose {new} over {old} on {obj}"


def demonstrate(state, *, vary_quotes=False):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as teacher:
        units = teach_substitutions(teacher, vary_quotes=vary_quotes)
        teacher.save(state)
    return units


def teach_substitutions(teacher, *, vary_quotes=False):
    units = {}
    for kind in ("index", "attribute"):
        lesson = None
        for obj, old, new, prefix in (("bag", "original", "wanted", "sample = "),
                                       ("row", "old", "new", "def pick(row):\n    return ")):
            def show(word):
                quote = "'" if vary_quotes and obj == "row" else '"'
                suffix = f"[{quote}{word}{quote}]" if kind == "index" else f".{word}"
                return prefix + obj + suffix + "\n"

            taught = teacher.preview_working_edits(
                "demo.py", show(new), parent=show(old), unit="auto" if lesson is None else None,
                lesson_id=lesson, instruction=phrase(kind, obj, old, new))
            lesson, = taught["lesson_ids"]
        require(taught["pattern"] == "supported", "missing lesson")
        units[kind] = taught["unit"]
    return units


def replay_patch(project, raw, answer):
    with TemporaryDirectory() as folder:
        work = Path(folder)
        file = work / project.module
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(raw)
        execute(work, environment(work), ["git", "apply", "--no-index", "-"], data=answer["patch"].encode())
        require(digest(file.read_bytes()) == answer["after"], "patch and tested bytes differ")
        require([p for p in work.rglob("*") if p.is_file()] == [file], "unexpected file in patch")


def trial(root, state, project, baseline, raw, kind, receiver, old, *, budget=None, same_context=False,
          omit_receiver=False, compare_bindings=False, require_frame=False, compare_lessons=False):
    from substrate.world_adapter import WorldAdapter

    measured = []
    instruction = None if compare_lessons else phrase(kind, "?" if omit_receiver else receiver, old, "?")

    def observe(path, text, *, trace=False):
        source = text.encode()
        require(len(measured) < (budget if budget is not None else 256), "measurement limit")
        allowed = None if compare_bindings else receiver
        permitted_kind = None if compare_lessons else kind
        require(path == project.module and permitted(raw, source, permitted_kind, allowed), "outside permitted field reads")
        measured.append(digest(source))
        report, events = run_suite(root, project, source, trace=trace)
        if trace and require_frame:
            frames = {item["check"]: item["frames"] for item in events if item["check"] in report["failed"]}
            positions = {item["check"]: item["positions"] for item in events if item["check"] in report["failed"]}
            record.setdefault("tracebacks", []).append(frames)
            record.setdefault("positions", []).append(positions)
        names = sorted(report["passed"] + report["failed"])
        require(digest(json.dumps(names).encode()) == baseline["names"], "changed test names")
        return (report, events) if trace else report

    record = dict(instruction=instruction, before=digest(raw), patch=False)
    try:
        with closing(WorldAdapter.load(state)) as agent:
            checks = dict(checker=observe, coverage=lambda path, text: observe(path, text, trace=True),
                          trial_budget=budget, compare_bindings=compare_bindings, require_frame=require_frame)
            if compare_lessons:
                answer = agent.compare_working_lessons(project.module, raw.decode(), **checks)
                detail = answer["lesson_comparison"]
                require(detail["eligible"] == detail["total"] == 2, "missing competing operation")
                record.update(planned=detail["planned"], alternatives=detail["alternatives"])
            else:
                answer = agent.complete_working_edit(project.module, raw.decode(), instruction,
                                                     same_context=same_context, **checks)
                detail = answer.get("completion", {})
                if compare_bindings:
                    record.update(bindings=detail.get("bindings"), carried=detail.get("carried"))
                if omit_receiver:
                    record["shared"] = detail.get("shared")
                if same_context:
                    record["pool"] = detail.get("pool")
        require(detail.get("runs", 0) == len(measured), "measurement accounting")
        if budget is not None:
            record.update(budget=budget, upper_bound=detail.get("upper_bound"), inputs=detail.get("inputs"))
            require(len(measured) <= budget, "exceeded the authorised budget")
        patch = bool(answer["patch"])
        require(not patch or answer["after"] in measured, "unchecked result")
        record.update(status=detail.get("status", answer["pattern"]), words=detail.get("words", []),
                      location=detail.get("location"), outcomes=detail.get("outcomes", []),
                      completed=answer.get("instruction"), lines=answer["changed"], patch=patch,
                      after=answer["after"])
    except subprocess.TimeoutExpired:
        record.update(status="timeout")
    except (ValueError, RuntimeError, SyntaxError) as exc:
        record.update(status="error", reason=str(exc).splitlines()[0][:180])
    if record["patch"]:
        replay_patch(project, raw, answer)
    return dict(record, runs=len(measured), distinct=len(set(measured)))


def compare(siblings, name, state, project, destination, *, budget=None, same_context=False, omit_receiver=False,
            compare_bindings=False, require_frame=False, compare_lessons=False):
    with TemporaryDirectory() as folder:
        root = Path(folder) / name
        stage(siblings, name, project, root, require_frame=require_frame)
        original, cases = snapshot(siblings, name, project)
        baseline = control(root, project, original)
        data = dict(revision=project.commit, file=project.module, tests=project.tests,
                    control=baseline, cases=[], original={})
        options = dict(budget=budget, same_context=same_context, omit_receiver=omit_receiver,
                       compare_bindings=compare_bindings, require_frame=require_frame, compare_lessons=compare_lessons)
        for case in cases:
            kind, receiver = case["kind"], case["receiver"]
            wrong = damage(original, case)
            args = root, state, project, baseline
            phrases = {"three": "?"} if omit_receiver else {"both": "?", "named": case["wrong"]}
            label = f"{kind} {receiver}"
            if compare_lessons:
                # Neither operation nor object goes to the learner or the edit boundary.
                phrases = {"lessons": None}
                kind = receiver = None
            results = {key: trial(*args, wrong, kind, receiver, old, **options) for key, old in phrases.items()}
            if label not in data["original"]:
                data["original"][label] = trial(*args, original, kind, receiver, "?", **options)
            for result in results.values():
                result["exact"] = result["patch"] and result["after"] == baseline["sha256"]
            failed = run_suite(root, project, wrong)[0]["failed"]
            record = dict(case=case, failed=failed, **results)
            data["cases"].append(record)
            print(name, case["id"][:8], len(failed), *(r["status"] for r in results.values()), flush=True)
        print(name, write(destination, data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("siblings", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true", help="run inspected tests in temporary copies")
    parser.add_argument("--project", choices=list(PROJECTS))
    parser.add_argument("--trial-budget", type=int, help="approve a complete comparison of competing inputs")
    parser.add_argument("--omit-receiver", action="store_true", help="withhold the object and both field names")
    parser.add_argument("--require-frame", action="store_true", help="require a failing traceback at a changed site")
    parser.add_argument("--compare-lessons", action="store_true", help="withhold the operation as well")
    parser.add_argument("--compare-bindings", action="store_true",
                        help="permit comparing a consistent change on any one object with observed alternatives")
    parser.add_argument("--same-context", action="store_true", help="require a word in the demonstrated role")
    parser.add_argument("--vary-quotes", action="store_true", help="use single quotes in the second key example")
    args = parser.parse_args()
    if args.require_frame and not args.omit_receiver:
        parser.error("--require-frame in this comparison needs --omit-receiver")
    if args.compare_bindings and (not args.omit_receiver or args.trial_budget is None):
        parser.error("--compare-bindings needs --omit-receiver and --trial-budget")
    if args.compare_lessons and not (args.compare_bindings and args.same_context):
        parser.error("--compare-lessons needs --compare-bindings and --same-context")
    names = [args.project] if args.project else list(PROJECTS)
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as folder:
        state = Path(folder) / "state"
        if args.check:
            print("taught", demonstrate(state, vary_quotes=args.vary_quotes), flush=True)
        for name in names:
            if args.check:
                compare(args.siblings, name, state, PROJECTS[name], args.output / f"{name}.json",
                        budget=args.trial_budget, same_context=args.same_context, omit_receiver=args.omit_receiver,
                        compare_bindings=args.compare_bindings, require_frame=args.require_frame,
                        compare_lessons=args.compare_lessons)
            else:
                _, cases = snapshot(args.siblings, name, PROJECTS[name])
                print(name, write(args.output / f"{name}-sample.json", cases))


if __name__ == "__main__":
    main()
