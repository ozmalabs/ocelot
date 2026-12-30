"""Teach an identifier lifecycle on two examples. Grade the resulting three-file Ozagia patch separately."""
import argparse
import ast
from contextlib import closing
from dataclasses import dataclass
import difflib
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from substrate.world_adapter import WorldAdapter
from .repair.fixtures import write
from .run import environment, execute, require, unpack
from .transfer.inputs import digest, git, version

PARENT = "5a08c8b49f50984150bcf7d18a5b23126e16d533"
RESULT = "a0b393243b5cd0b0c60c77c6609655d53d61c430"
STATE = "src/ozagia/core/outcomes/state.py"
STORE = "src/ozagia/core/outcomes/store.py"
TEST = "tests/test_outcomes.py"
PATHS = (STATE, STORE, TEST)
PHRASE = ("protect project_links with project_link_ids on intent request link conflict OutcomeConflictError "
          "retry unlink_project link_project project:three key link_id")
NOTES = """# Link IDs are never reusable, including after unlinking. This keeps
# delayed/stale unlink requests from targeting a later association.
"""
SIGNALS = ("declare", "reject", "remember", "check", "retry")


@dataclass(frozen=True)
class Story:
    active: str
    history: str
    key: str
    request: str
    kind: str
    conflict: str
    lookup: str
    missing: str
    drop: str
    add: str
    value: str

    def phrase(self):
        return (f"protect {self.active} with {self.history} on {self.lookup} request {self.request} "
                f"conflict {self.conflict} retry {self.drop} {self.add} {self.value} key {self.key}")


DESKS = Story("desks", "desk_codes", "code", "ticket", "Desk", "DuplicateDesk", "department",
              "NoDesk", "free_desk", "book_desk", "C:1")
CARDS = Story("cards", "card_refs", "ref", "token", "Card", "DuplicateCard", "reader",
              "NoCard", "drop_card", "issue_card", "J:2")


def examples(s, *, notes):
    """Write only the teacher's sample fragments. No project file is an input."""
    table, history, key, conflict = s.active, s.history, s.key, s.conflict
    if s == DESKS:
        opening, final, owner, attach = "prepare()", "finish()", "counter", "tag"
    else:
        opening, final, owner, attach = "start(timer)", "return True", "library", "pin"

    customer = "member" if s == DESKS else "recipient"

    def pair(cue, parameters, old, extra, *, replace=False, last=False):
        start = f"def example_{cue.split()[0]}_{table}({parameters}):\n    {opening}\n    "
        ending = "\n" if last else f"\n    {final}\n"

        def body(text):
            return start + text.replace("\n", "\n    ") + ending

        return cue, body(old), body(extra if replace else old + "\n" + extra)

    yield pair(f"track {table} in {history}", "self", f"self.{table}: dict[str, {s.kind}] = {{}}",
               notes + f"self.{history}: set[str] = set()")
    yield pair(f"reject {table} via {history}", f"{owner}, {key}",
               f'if {key} in {owner}.{table}:\n    raise {conflict}(f"project link {{{key}!r}} already exists")',
               f'if {key} in {owner}.{history}:\n    raise {conflict}(f"project link {{{key}!r}} was already used")',
               replace=True)
    yield pair(f"remember {table} in {history}", f"{owner}, {key}, record, payload",
               f"{owner}.{table}[{key}] = {attach}(record, payload)", f"{owner}.{history}.add({key})", last=True)
    yield pair(f"check {s.request} in {history} after {s.lookup} raising {conflict}", f"{owner}, {s.request}, {customer}",
               f"{owner}.{s.lookup}({customer})",
               f'if {s.request} in {owner}.{history}:\n    raise {conflict}(f"project link {{{s.request}!r}} was already used")')
    yield pair(f"retry {s.drop} via {s.add} for {s.value} using {key} expecting {conflict}",
               f"{owner}, intent, first",
               f'with pytest.raises({s.missing}):\n    {owner}.{s.drop}(intent, first["{key}"])',
               f'with pytest.raises({conflict}, match="already used"):\n    '
               f'{owner}.{s.add}(intent, "{s.value}", {key}=first["{key}"])', last=True)


def sha(text):
    return sha256(text.encode()).hexdigest()


def coach(history):
    """The five instructor-supplied structural checks have no target file or address."""
    def inspect(sources):
        flags = set()
        for path, text in sources.items():
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.AnnAssign) and getattr(node.target, "attr", None) == history:
                    flags.add("declare")
                if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
                    if any(getattr(rhs, "attr", None) == history for rhs in node.test.comparators):
                        flags.add("reject" if path.endswith("state.py") else "check")
                if (isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "add"
                        and getattr(node.func.value, "attr", None) == history):
                    flags.add("remember")
                if isinstance(node, ast.With) and any(
                        isinstance(n, ast.Constant) and n.value == "already used" for n in ast.walk(node)):
                    flags.add("retry")
        inspect.calls += 1
        return dict(sources={k: sha(v) for k, v in sources.items()}, suite_sha256=digest([history, SIGNALS]),
                    passed=sorted(flags), failed=sorted(set(SIGNALS) - flags))

    inspect.calls = 0
    return inspect


def teach(session, *, notes=""):
    batches = [list(examples(story, notes=notes)) for story in (DESKS, CARDS)]
    with closing(WorldAdapter(seeds=())) as teacher:
        for turn in zip(*batches, strict=True):
            lesson = None
            for cue, before, after in turn:
                answer = teacher.preview_working_edits(
                    "give.py", after, parent=before, within=True, unit="function_definition.body/*",
                    lesson_id=lesson, instruction=cue)
                lesson, = answer["lesson_ids"]
            require(answer["pattern"] == "supported", f"lesson {cue}: {answer['pattern']}")
        routine = None
        for story, batch in zip((DESKS, CARDS), batches, strict=True):
            steps, originals, revised = zip(*batch, strict=True)

            def files(rows):
                return {"library/state.py": "\n".join(rows[:3]), "serve.py": rows[3], "test.py": rows[4]}

            checks = coach(story.history)
            run = teacher.preview_file_sequence(files(originals), list(steps), check_files=checks)
            require(bool(run["patch"]), f"demonstration withheld: {run['pattern']}")
            require({r["path"]: r["after"] for r in run["files"]} == {k: sha(v) for k, v in files(revised).items()},
                    "the example changed outside the demonstrated region")
            response = teacher.teach_edit_sequence(run["request_id"], story.phrase(), routine_id=routine)
            routine = response["routine_id"]
        require(response["pattern"] == "supported", "the examples do not demonstrate one sequence")
        teacher.save(session)
    return digest(batches)


def preview(session, sources, *, phrase=PHRASE, history="project_link_ids"):
    checks = coach(history)
    with closing(WorldAdapter.load(session)) as student:
        answer = student.preview_file_sequence(sources, instruction=phrase, check_files=checks)
    return answer, checks.calls


def apply(sources, reply):
    require(reply["patch"] and reply["status"] == "preview", f"no patch: {reply['pattern']}")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        env = environment(root)
        for path, text in sources.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(text.encode())
        execute(root, env, ["git", "apply", "--no-index", "-"], data=reply["patch"].encode())
        result = {path: (root / path).read_bytes().decode() for path in sources}
    require({r["path"]: r["after"] for r in reply["files"]} == {k: sha(v) for k, v in result.items()},
            "reported sources and applied patch differ")
    return result


def controls(session, sources, result, actions):
    with closing(WorldAdapter.load(session)) as student:
        checks = coach("project_link_ids")
        inconsistent = list(actions)
        inconsistent[3] = inconsistent[3].replace("project_link_ids", "unrelated")
        mixed = student.preview_file_sequence(sources, inconsistent, check_files=checks)
        require(len(mixed["steps"]) == 4 and checks.calls > 0, "did not test the inconsistent step")
    missing, _ = preview(session, sources, phrase=PHRASE.replace("request link ", "request absent "))
    require(len(missing["steps"]) == 4, "the missing local must stop the guard")
    repeat, _ = preview(session, result)
    alternate = PHRASE.replace("project_link_ids", "retired").replace("project:three", "project:four")
    changed, _ = preview(session, sources, phrase=alternate, history="retired")
    alternate_files = apply(sources, changed)
    require(all(alternate_files[k] == v.replace("project_link_ids", "retired").replace("project:three", "project:four")
                for k, v in result.items()), "a repeated word was lost")
    rejected = dict(conflict=mixed, missing=missing, repeat=repeat)
    for label, answer in rejected.items():
        require(not answer["patch"] and all(f["before"] == f["after"] for f in answer["files"]),
                f"released a partial patch: {label}")
    return dict(stopped={k: v["pattern"] for k, v in rejected.items()}, alternate=digest(alternate_files))


def predict(sources, notes):
    # No checkout or historical result enters this function.
    with TemporaryDirectory() as folder:
        session = Path(folder) / "saved"
        examples_id = teach(session, notes=notes)
        reply, runs = preview(session, sources)
        files = apply(sources, reply)
        routine = reply["routine"]
        record = dict(examples=examples_id, notes=bool(notes), instruction=PHRASE, steps=routine["instructions"],
                      checks=runs, changes=reply["changed"], patch=reply["patch"], preview=digest(files))
        if not notes:
            record["controls"] = controls(session, sources, files, record["steps"])
    return files, record


# These tests are never visible to the editing session. The original
# suite accepts either of the two duplicate checks independently.
LAYER_TESTS = '''"""Independent checks of a rejected request and a rejected replay."""
import json

import pytest

from ozagia.core.outcomes import OutcomeConflictError, OutcomeIntegrityError, OutcomeStore, records, state


def removed(tmp_path):
    store = OutcomeStore(tmp_path, state_dir=tmp_path / "local")
    intent = store.submit_intent("Check the link lifecycle", intent_id="trial")["intent_id"]
    store.link_project(intent, "source", link_id="once")
    store.unlink_project(intent, "once")
    prior = [records.OutcomeRecord.from_dict(json.loads(line)) for line in store.journal.read_text().splitlines()]
    return store, intent, prior


def test_replay(tmp_path):
    _, intent, prior = removed(tmp_path)
    link = prior[-2]
    retry = records.make_record(
        seq=prior[-1].seq + 1, prev_hash=prior[-1].record_hash, timestamp=prior[-1].timestamp,
        actor=link.actor, intent_id=intent, event=link.event, payload=link.payload, idempotency_key="new-request")
    with pytest.raises(OutcomeIntegrityError, match="already used") as caught:
        state.replay_records([*prior, retry])
    assert isinstance(caught.value.__cause__, OutcomeConflictError)


def test_before_write(tmp_path, monkeypatch):
    store, intent, prior = removed(tmp_path)
    invoked = []

    def check(build, **options):
        invoked.append(True)
        build(state.replay_records(prior))
        pytest.fail("store prepared a reused ID")

    monkeypatch.setattr(store, "_execute", check)
    with pytest.raises(OutcomeConflictError, match="already used"):
        store.link_project(intent, "destination", link_id="once")
    assert invoked
'''
PROJECT_FAILURE = "test_project_links_are_independent_reversible_and_primary_scoped"
PROBES = {"test_before_write", "test_replay"}


def omissions(original, result):
    """Remove one contiguous change from the applied files, for grading only."""
    versions = []
    for path in PATHS:
        before = original[path].splitlines(True)
        after = result[path].splitlines(True)
        for kind, i, j, k, stop in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
            if kind != "equal":
                partial = "".join(after[:k] + before[i:j] + after[stop:])
                versions.append({**result, path: partial})
    return dict(zip(SIGNALS, versions, strict=True))


def score(original, checked, notes, reference):
    """Only reviewed byte strings are eligible for execution."""
    require(notes == reference, "the instructed prose run must match all three reviewed files")
    expected = "".join("        " + line for line in NOTES.splitlines(True))
    require(reference[STATE].count(expected) == 1, "could not identify the two supplied lines")
    plain = {**reference, STATE: reference[STATE].replace(expected, "")}
    require(checked == plain, "unreviewed edit beyond omitting the supplied comments")
    report = {}
    for path in PATHS:
        syntax = ast.dump(ast.parse(checked[path], type_comments=True))
        same = syntax == ast.dump(ast.parse(reference[path], type_comments=True))
        require(same and original[path] != reference[path], "mismatched syntax or unchanged file")
        report[path] = dict(parsed=same, exact=checked[path] == reference[path], exact_with_notes=True,
                            historical=sha(reference[path]))
    return report


def measure(repo, files):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        unpack(repo, root, PARENT, ["src/ozagia", TEST])
        for path, text in files.items():
            (root / path).write_bytes(text.encode())
        (root / "test_layers.py").write_text(LAYER_TESTS)
        env = environment(root)
        env.update(PYTHONPATH=str(root / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        args = [sys.executable, "-B", "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider",
                "--tb=short", "--junitxml", "result.xml", TEST, "test_layers.py"]
        status, log = execute(root, env, args, allow_failure=True)
        require(status in (0, 1), log[-800:])
        cases = list(ElementTree.parse(root / "result.xml").iter("testcase"))
        names = {c.get("name") for c in cases}
        require(len(cases) == len(names) == 32 and PROBES | {PROJECT_FAILURE} <= names
                and all(c.find("error") is None and c.find("skipped") is None for c in cases), log[-800:])
        failures = {c.get("name") for c in cases if c.find("failure") is not None}
        require(bool(status) == bool(failures), log[-800:])
        return dict(names=digest(sorted(names)), passed=len(names - failures), failed=sorted(failures),
                    sources=digest(files))


def examine(repo, *, check):
    original = {path: version(repo, PARENT, path) for path in PATHS}
    checked, plain = predict(original, "")
    notes, supplied = predict(original, NOTES)
    # The historical answer first enters here, after both predictions.
    require(git(repo, "rev-parse", f"{RESULT}^").strip() == PARENT, "different history")
    reference = {path: version(repo, RESULT, path) for path in PATHS}
    compared = score(original, checked, notes, reference)
    report = dict(parent=PARENT, revision=RESULT, ordinary=plain, supplied=supplied, comparison=compared)
    if check:
        conditions = dict(parent=original, new_test={**original, TEST: checked[TEST]}, preview=checked, prose=notes,
                          **omissions(original, checked))
        tests = {key: measure(repo, files) for key, files in conditions.items()}
        require(len({t["names"] for t in tests.values()}) == 1, "the checks changed")
        all_three = PROBES | {PROJECT_FAILURE}
        expected = dict(parent=PROBES, new_test=all_three, preview=set(), prose=set(), declare=all_three,
                        reject={"test_replay"}, remember=all_three, check={"test_before_write"}, retry=set())
        for key, wanted in expected.items():
            require(tests[key]["failed"] == sorted(wanted), (key, tests[key]))
        report.update(probes=sha(LAYER_TESTS), tests=tests)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="trusted Ozagia Git checkout")
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true", help="run trusted historical code in temporary directories")
    args = parser.parse_args()
    print(write(args.output, examine(args.repo, check=args.check)))


if __name__ == "__main__":
    main()
