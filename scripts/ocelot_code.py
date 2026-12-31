"""Preview a native Ocelot code change. Single-file writes use Ozagia's reviewed dispatcher."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import json
import os
import shlex
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    # Both launch forms must use this checkout's engine. A user-site
    # installation can otherwise silently resolve to an older checkout.
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root), str(root / "runners/dsl/python")]

from domains.repository_snapshot import (
    EDITOR_SUFFIXES, MAX_BYTES, MAX_COMPARISON_FILES, MAX_PRACTICE_FILES, PRACTICE_SUFFIXES, read_commit, tracked_paths,
)


def source_path(root: Path, name: str, *, practice=False) -> Path:
    """Only ordinary files named relative to the requested workspace."""
    suffixes = PRACTICE_SUFFIXES if practice else EDITOR_SUFFIXES
    if (not name or Path(name).is_absolute() or name != Path(name).as_posix()
            or any(part.lower() in ("..", ".", ".git", ".ozagia") for part in name.split("/"))
            or (Path(name).suffix not in suffixes and Path(name).name != "requirements.txt")):
        raise ValueError(f"expected a relative source path, got {name!r}")
    path = root / name
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_size > MAX_BYTES):
        raise ValueError(f"expected a regular, unlinked source of at most 4 MiB at {name!r}")
    return path


def _read_sources(root: Path, files: list[str], *, practice=False) -> dict[str, str]:
    """Read only the named files. Preserve byte-order marks and line endings."""
    limit = MAX_PRACTICE_FILES if practice else 16
    if not 1 <= len(files) <= limit or len(set(files)) != len(files):
        raise ValueError(f"provide between 1 and {limit} distinct files")
    sources = {}
    remaining = MAX_BYTES
    for name in files:
        with source_path(root.resolve(), name, practice=practice).open("rb") as stream:
            raw = stream.read(remaining + 1)
        remaining -= len(raw)
        if remaining < 0:
            raise ValueError("source snapshots exceed 4 MiB")
        sources[name] = raw.decode("utf-8")
    return sources


def _test_support(args):
    """Snapshot the explicitly named local Python dependencies of a trusted test."""
    if not args.test_support:
        return {}
    root = args.root.resolve(strict=True)
    sources, remaining = {}, MAX_BYTES

    def raise_walk_error(exc):
        raise exc

    def modules(folder):
        for base, dirs, files in os.walk(folder, onerror=raise_walk_error):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
            if any((Path(base) / d).is_symlink() for d in dirs):
                raise ValueError("test support cannot include linked directories")
            for name in sorted(files):
                if not name.startswith(".") and name.endswith(".py"):
                    yield (Path(base) / name).relative_to(root).as_posix()

    for name in args.test_support:
        path = root / name
        if (not name or Path(name).is_absolute() or name != Path(name).as_posix()
                or any(p.startswith(".") for p in name.split("/")) or path.resolve(strict=True) != path):
            raise ValueError("use unlinked, root-relative Python test support")
        directory = path.is_dir()
        start = len(sources)
        for module in modules(path) if directory else (name,):
            if directory and module in args.files:
                continue
            if module in sources or module in args.files or not module.endswith(".py"):
                raise ValueError("test support must contain distinct Python modules outside the editable files")
            with source_path(root, module).open("rb") as stream:
                data = stream.read(remaining + 1)
            remaining -= len(data)
            if remaining < 0 or len(sources) >= 1536 or b"\0" in data:
                raise ValueError("supply at most 4 MiB and 1536 UTF-8 Python support files")
            sources[module] = data.decode("utf-8")
        if len(sources) == start:
            raise ValueError(f"no supporting Python modules in {name!r}")
    return sources


def preview(root: Path, files: list[str], instructions: str) -> dict:
    from domains.repository_coding import propose

    return propose(instructions, _read_sources(root, files))


def edit(root, script, *, write=False):
    """Ozagia adapter callback. Only the dispatcher may authorize a write."""
    from domains.repository_coding import propose
    from ozagia.edit import txn
    from ozagia.edit.code_edit import CodeEditError
    from ozagia.edit.native_graph import owned

    root = Path(root).resolve()
    file = script["file"]
    allowed = {"file", "engine", "ops", "base_sha256", "review", "apply", "approvals"}
    ops = script.get("ops")
    if (set(script) - allowed or script.get("engine", "ocelot_code") != "ocelot_code"
            or not isinstance(ops, list) or len(ops) != 1 or not isinstance(ops[0], dict)
            or set(ops[0]) != {"op", "instructions"} or ops[0]["op"] != "instruct_change"
            or not isinstance(ops[0]["instructions"], str)):
        raise CodeEditError("expected one instruct_change operation with instructions")
    source_path(root, file)
    if owned(root, file):
        raise CodeEditError("graph-owned files require Ozagia's native graph editor")
    suffixes = (*EDITOR_SUFFIXES, ".txt") if Path(file).name == "requirements.txt" else EDITOR_SUFFIXES
    src = txn.read_source(root, file, suffixes=suffixes, max_bytes=MAX_BYTES, error_cls=CodeEditError)
    txn.check_base(src, script.get("base_sha256"), CodeEditError)
    proposal = propose(ops[0]["instructions"], {file: src.raw.decode("utf-8")})
    if proposal["status"] == "needs_clarification":
        raise CodeEditError(proposal["reason"])
    revision, = proposal["revisions"]
    text = revision.get("updated", src.raw.decode("utf-8"))
    body = text.removeprefix("\ufeff") if src.bom else text
    after = txn.sha256_bytes(txn.encode_text(src, body))
    if (revision["path"], revision["before"], revision["after"]) != (file, src.sha256, after):
        raise CodeEditError("coding proposal does not match source bytes")
    if src.path.suffix == ".py":
        try:
            compile(body, file, "exec", dont_inherit=True)
        except (ValueError, SyntaxError) as exc:
            raise CodeEditError(f"invalid Python proposal: {exc}") from exc
    backup = None
    if write:
        if txn.reviewed.get() != (file, src.sha256, after, None):
            raise CodeEditError("apply with a reviewed Ozagia transaction")
        if after == src.sha256:
            raise CodeEditError("already satisfied, nothing to write")
        backup = txn.write_source(root, src, body, error_cls=CodeEditError)
    return {
        "ok": True, "status": proposal["status"], "engine": "ocelot_code", "file": file,
        "base_sha256": src.sha256, "new_sha256": after, "ops": ops,
        "before": {"lines": len(src.text.splitlines()), "sha256": src.sha256},
        "after": {"lines": len(body.splitlines()), "sha256": after},
        "applied": write, "backup": backup, "graph_stale": write,
        "diff_view": proposal["patch"], "native_graph": proposal["native_graph"],
    }


def reviewed_edit(root, file, instructions, *, base_sha256=None, review=None, apply=False):
    """Recompute the proposal inside Ozagia, which checks review pins and host policy."""
    from ozagia.edit.governed import dispatch
    script = {
        "engine": "ocelot_code", "file": file,
        "ops": [{"op": "instruct_change", "instructions": instructions}],
        "base_sha256": base_sha256, "review": review,
    }
    return dispatch(root, script, apply, edit)


def _unique_object(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate key in JSON input")
    return values


def _publish_session(world, destination: Path, root: Path):
    """Publish a private, complete checkpoint without replacing any existing file."""
    parent = destination.parent.resolve(strict=True)
    if (parent.is_relative_to(root.resolve())
            or any(part.lower() in (".git", ".ozagia") for part in parent.parts)):
        raise ValueError("save the session outside the source tree and repository metadata")
    with TemporaryDirectory(dir=parent) as scratch:
        saved = Path(scratch) / "agent.save"
        world.save(saved)
        saved.chmod(0o600)
        os.link(saved, parent / destination.name)


def _load_examples(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("supply a regular trusted example file")
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("example file exceeds 64 KiB")
    try:
        contract = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except RecursionError as exc:
        raise ValueError("example file is too deeply nested") from exc
    if not isinstance(contract, dict):
        raise ValueError("expected a JSON object with a function and examples")
    return contract


@contextmanager
def _suite_inputs(args, sources, selected):
    """Stage only named, trusted Git blobs. Keep tests out of a flat import root."""
    if args.tests_at is None:
        yield sources, selected, {}
        return
    paths = [p.as_posix() for p in selected]
    if (len(paths) > 128 or any(p.suffix != ".py" for p in selected)
            or len({p.name for p in selected}) != len(paths)):
        raise ValueError("select up to 128 Python tests with distinct module names")
    commit, tests, _ = read_commit(args.root, args.tests_at, paths)
    if sum(len(text.encode()) for text in tests.values()) > MAX_BYTES:
        raise ValueError("supply up to 4 MiB of UTF-8 test files")
    root = Path(args.python_root or ".")
    separate = []
    for file in selected:
        path = file.as_posix()
        if file.parent == root and path in sources:
            if (args.files or not (file.name.startswith("test_") or file.name.endswith("_test.py")
                                   or file.name in ("test.py", "tests.py"))):
                raise ValueError(f"test would shadow a selected source or production module: {path}")
            separate.append(path)
    inventory = {path: text for path, text in sources.items() if path not in separate}
    if not inventory:
        raise ValueError("no production sources remain after separating selected tests")
    with TemporaryDirectory(prefix="ocelot-tests-") as tmp:
        files = []
        for path in selected:
            target = Path(tmp) / path.name
            target.write_bytes(tests[path.as_posix()].encode())
            files.append(target)
        yield inventory, files, dict(test_commit=commit, test_files=paths, separated_tests=separate)


def _repair(args, sources, agent=None):
    from domains.repository_coding import repair

    def run(inventory=sources, **kwargs):
        if args.repair_from is not None:
            kwargs["repair_from"] = args.repair_from
        if args.clarify is not None:
            return agent.clarify_code_repair(args.clarify, inventory, detail=args.detail, **kwargs)
        request = agent.repair_code_change if agent is not None else repair
        return request(args.ticket, inventory, **kwargs)

    if args.repair_examples:
        from domains.repository_examples import example_checks

        inputs = _load_examples(args.repair_examples)
        if args.answer_json is not None:
            from domains.repository_coding import answer_example

            try:
                label = json.loads(args.answer_json, object_pairs_hook=_unique_object)
            except RecursionError as exc:
                raise ValueError("answer is too deeply nested") from exc
            inputs = answer_example(agent, args.clarify, inputs, label)
        with example_checks(sources, inputs, python_root=args.python_root or ".") as checks:
            return run(checks=checks, budget=args.trial_budget or 32)
    if args.repair_suite or args.repair_pytest:
        if args.repair_pytest:
            from domains.repository_pytest import pytest_checks as observe
        else:
            from domains.repository_checks import suite_checks as observe

        with _suite_inputs(args, sources, args.repair_suite or args.repair_pytest) as (inventory, files, pins):
            with observe(inventory, files, python_root=args.python_root or ".", records=args.repair_records) as checks:
                return {**run(inventory, checks=checks, budget=args.trial_budget or 32), **pins}
    if not args.repair_test:
        return run()
    from domains.repository_checks import unittest_checks

    with unittest_checks(sources, args.repair_test, test_files=args.repair_test_file,
                         controls=args.repair_control, python_root=args.python_root or ".") as checks:
        return run(checks=checks, budget=args.trial_budget or 32)


def _verify(args, agent):
    from domains.repository_checks import verify_proposal

    if not args.proposal_json.is_file() or args.proposal_json.is_symlink():
        raise ValueError("provide a reviewed regular proposal JSON file")
    with args.proposal_json.open("rb") as stream:
        raw = stream.read(16 * MAX_BYTES + 1)
    if len(raw) > 16 * MAX_BYTES:
        raise ValueError("proposal JSON exceeds 64 MiB")
    answer = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    commit = answer.get("commit") if isinstance(answer, dict) else None
    if not isinstance(commit, str) or len(commit) not in (40, 64):
        raise ValueError("expected the full Git commit recorded in a ticket response")
    revision, sources, _ = read_commit(args.root, commit, args.files, include_html=True)
    if revision != commit:
        raise ValueError("could not resolve the original Git commit")
    with _suite_inputs(args, sources, args.verify_suite or args.verify_pytest) as (inventory, files, pins):
        result = verify_proposal(agent, args.record_checks, answer, inventory, args.verify_test or (),
                                 examples=_load_examples(args.verify_examples) if args.verify_examples else None,
                                 test_files=args.verify_test_file, suite_files=files if args.verify_suite else (),
                                 pytest_files=files if args.verify_pytest else (), python_root=args.python_root or ".")
        return {**result, "commit": commit, **pins}


def _repeat_edit(args, scope):
    """Bind the preview to the same working bytes that supplied the example."""
    from domains.repository_coding import line_example, propose

    path, = args.files
    commit, original, _ = read_commit(args.root, args.revision or "HEAD", args.files)
    working = _read_sources(args.root, args.files)
    example = line_example(path, original[path], working[path], scope=scope)
    instructions = example.pop("instructions")
    if args.load_session or args.save_session:
        result = _session_preview(args, instructions, working=working)
    else:
        result = propose(instructions, working)
    result.update(instructions=instructions, example={**example, "commit": commit})
    return result


def _practice(args, agent):
    if args.from_commit is not None:
        revision, name = args.from_commit
        return agent.learn_committed_edit(args.root, revision, args.files[0], name, args.describe_edit,
                                          infer_unit=args.unit == "auto", lesson_id=args.lesson[0] if args.lesson else None)
    working = _read_sources(args.root, args.files, practice=True)
    if args.test_edits:
        from domains.practice_checks import _confirm, _observe, preview as tested_preview

        support = _test_support(args)
        if args.compare_lessons:
            with _observe(working, args.test_edits, positions=args.require_frame and args.compare_bindings,
                          calls=args.rejected_keyword, support=support) as checker:
                if len(working) > 1:
                    return agent.compare_file_lessons(working, check_files=checker, coverage=checker.coverage,
                                                      trial_budget=args.trial_budget or 32,
                                                      require_frame=args.require_frame)
                path, = working
                return agent.compare_working_lessons(path, working[path], checker=checker, coverage=checker.coverage,
                                                     trial_budget=args.trial_budget or 32,
                                                     compare_bindings=args.compare_bindings,
                                                     rejected_keyword=args.rejected_keyword,
                                                     joint_keyword=args.joint_keyword,
                                                     follow_keyword=args.follow_keyword,
                                                     require_frame=args.require_frame)
        if args.infer_word:
            path, = working
            with _observe(working, args.test_edits, positions=args.require_frame and not args.within,
                          support=support) as checker:
                return agent.complete_working_edit(path, working[path], args.ask_edit, checker=checker,
                                                   coverage=checker.coverage, trial_budget=args.trial_budget,
                                                   same_context=args.same_context, within=args.within,
                                                   compare_bindings=args.compare_bindings,
                                                   require_frame=args.require_frame)
        if args.answer_edit:
            request, choice = args.answer_edit
            return _confirm(agent, working, args.test_edits, (int(request), choice), support=support)
        if args.ask_sequence is not None:
            return tested_preview(agent, working, args.test_edits, support=support, ask_sequence=args.ask_sequence,
                                  routine_id=args.routine, target_sites=args.target_site)
        if args.sequence_edits is not None:
            if not args.sequence_edits.is_file() or args.sequence_edits.is_symlink():
                raise ValueError("use a regular file for the ordered lessons")
            with args.sequence_edits.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError("supply up to 64 KiB of ordered lessons")
            steps = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
            if not isinstance(steps, list):
                raise ValueError("supply an array of ordered lessons")
            return tested_preview(agent, working, args.test_edits, support=support, steps=steps, reorder=args.allow_reordering,
                                  together=args.check_together, target_sites=args.target_site)
        lessons = args.recall_edits or args.lesson
        return tested_preview(agent, working, args.test_edits, support=support, instruction=args.ask_edit,
                              lesson_id=lessons[0] if lessons else None,
                              unit=args.unit, keep_lines=args.keep_line, within=args.within,
                              target_sites=args.target_site)
    if args.supply_edit is not None:
        path, = working
        return agent.preview_dependent_edit(path, working[path], instruction=args.ask_edit, supply=args.supply_edit,
                                            lesson_id=args.lesson[0] if args.lesson else None,
                                            target_sites=args.target_site)
    if args.ask_edit is not None:
        return agent.preview_working_files(working, instruction=args.ask_edit, unit=args.unit, heredoc=args.heredoc,
                                           within=args.within,
                                           lesson_id=args.lesson[0] if args.lesson else None,
                                           observations=_load_examples(args.observations) if args.observations else None,
                                           keep_lines=args.keep_line, target_sites=args.target_site)
    if args.answer_edit:
        request, choice = args.answer_edit
        return agent.answer_working_files(working, int(request), choice, omit_sites=args.omit_site)
    if args.learn_edits:
        commit, originals, _ = read_commit(args.root, args.revision or "HEAD", args.files, practice=True)
        lesson = args.lesson[0] if args.lesson else None
        scope = (int(args.scope_answer[0]), args.scope_answer[1]) if args.scope_answer else None
        return dict(agent.preview_working_files(working, parents=originals,
                                                lesson_id=lesson, keep_lines=args.keep_line,
                                                unit=args.unit, teach_sites=args.teach_site,
                                                target_sites=args.target_site, teach_pairs=args.teach_pair,
                                                follow_site=args.follow_site, follow_keys=args.follow_keys,
                                                follow_rows=args.follow_rows, within=args.within,
                                                instruction=args.describe_edit,
                                                scope_answer=scope, heredoc=args.heredoc), commit=commit)
    return agent.preview_working_files(working, lesson_ids=args.recall_edits,
                                       keep_lines=args.keep_line, unit=args.unit, target_sites=args.target_site,
                                       within=args.within, heredoc=args.heredoc)


def _edit_site(point):
    location = f"{point['path']}:" if "path" in point else ""
    return location + str(point["line"]) + (f":{point['column']}" if "column" in point else "")


def _explain_signature(location):
    owner = location["owner"]
    print(f"Parameter list · {location['path']}:{location['lines'][0]} · "
          f"the failures reached code in {owner[0]} at line {owner[1]}", file=sys.stderr)
    print("Check which callers rely on the default.", file=sys.stderr)


def _joint_line(s):
    line = f"{s['path']}:{s['start']}" if "path" in s else str(s["start"])
    return f"{line}:{s['column']}" if "column" in s else line


def _joint_lines(item):
    return ", ".join(map(_joint_line, item["sites"]))


def _scope_hint(question, *, review=False):
    if "line" not in question:
        return None
    point = _edit_site(question)
    if "owner_sites" in question:
        lines = [f"The example added code inside {question['source_owner']}. Choose a location to review."]
        for site in question["owner_sites"]:
            match = "same neighbour" if site["exact"] else "different neighbour"
            lines.append(f"  --target-site {_edit_site(site)} · {site['owner'] or 'no named owner'} · {match}")
        return "\n".join(lines)
    if "missing_roles" in question:
        # Enclosing roles can be names or pairs of depth and role.
        roles = [role if isinstance(role, str) else role[1] for role in question["missing_roles"]]
        if review:
            return f"Line {point} lacks {roles}. Check that the same change makes sense here."
        return (f"Line {point} lacks the context {roles} shared by the examples. "
                f"An example here could resolve lines {question['covers']}.")
    if "sites" in question:
        return f"Line {point} matches at fields {question['sites']}. Show which occurrence to change."
    if "scope" in question:
        fields = json.dumps(question["scope"], ensure_ascii=False)
        return f"An example for {fields} at line {point} could resolve lines {question['covers']}."
    if question.get("exception") == "reserved":
        if names := question.get("bindings"):
            return f"At {point} check the local bindings of {', '.join(names)}. Show their intended scope."
        return f"At {point} a local binding differs. Check the intended meaning."
    if "exception" in question:
        return f"Line {point} partly matches an exception. Show how to handle it in the examples."


def _label(value):
    if value.lstrip().startswith(("[", "{")):
        return json.loads(value, object_pairs_hook=_unique_object)
    if value in ("true", "false"):
        return value == "true"
    return int(value)


def _function(args, agent):
    target = {}
    if args.files:
        path, = args.files
        target = {"path": path, "working": _read_sources(args.root, args.files)[path]}
    if args.target_site:
        target["target_site"], = args.target_site
    if args.answer_function:
        return agent.answer_function(*args.answer_function, **target)
    if args.recall_function is not None:
        return agent.recall_function(args.recall_function, **target)
    data = _load_examples(args.learn_function)
    if "functions" in data:
        from domains.practice_checks import _observe

        if set(data) != {"functions"} or not args.test_edits or args.target_site or args.lesson:
            raise ValueError("give a functions array with one --file and --test-edits without sites or lessons")
        with _observe({path: target["working"]}, args.test_edits, support=_test_support(args)) as checker:
            return agent.learn_functions(data["functions"], **target, checker=checker)
    if not isinstance(data.get("examples"), list):
        raise ValueError("supply an examples array of named inputs and expected outputs")
    if args.lesson:
        if set(data) != {"examples"}:
            raise ValueError("supply only examples when challenging a saved function")
        return agent.challenge_function(args.lesson[0], data["examples"], **target)
    if set(data) - {"probes", "choices", "predicate", "observed", "threshold", "collection"} != {"name", "parameters", "examples"}:
        raise ValueError("supply name, parameters and examples with optional probes, choices, predicate, observed, threshold or collection")
    if "observed" in data and not isinstance(data["observed"], list):
        raise ValueError("supply an array of observed results")
    if args.test_edits:
        from domains.practice_checks import _observe

        with _observe({path: target["working"]}, args.test_edits, support=_test_support(args)) as checker:
            return agent.learn_function(**data, **target, checker=checker)
    return agent.learn_function(**data, **target)


def _session_preview(args, instructions, *, working=None):
    from substrate.world_adapter import WorldAdapter

    if args.load_session:
        if not args.load_session.is_file() or args.load_session.is_symlink():
            raise ValueError("load a trusted local session file")
        try:
            agent = WorldAdapter.load(args.load_session)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
            raise ValueError("invalid agent session") from exc
    else:
        agent = WorldAdapter(seeds=())
    with closing(agent):
        if args.learn_function or args.answer_function or args.recall_function is not None:
            result = _function(args, agent)
        elif args.teach_sequence is not None:
            request, phrase = args.teach_sequence
            result = agent.teach_edit_sequence(int(request), phrase, routine_id=args.routine)
        elif (args.learn_edits or args.recall_edits is not None or args.answer_edit is not None
              or args.ask_edit is not None or args.compare_lessons or args.sequence_edits is not None
              or args.ask_sequence is not None):
            result = _practice(args, agent)
        elif args.proposal_json is not None:
            result = _verify(args, agent)
        elif args.record_checks is not None:
            with args.observations.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("observations exceed 4 MiB")
            checks = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
            if not isinstance(checks, dict) or set(checks) != {"parent", "candidate"}:
                raise ValueError("provide parent and candidate observations")
            result = agent.record_code_checks(args.record_checks, **checks)
        elif args.replay is not None:
            result = agent.replay_code_change(args.replay, _read_sources(args.root, args.files))
        elif args.ticket is not None or args.clarify is not None:
            commit, sources, omitted = read_commit(args.root, args.revision or "HEAD", args.files, include_html=True)
            if args.repair:
                result = _repair(args, sources, agent)
            elif args.clarify is not None:
                result = agent.clarify_code_change(args.clarify, sources, instructions=instructions,
                                                   lessons=args.lesson, prepend=args.prepend)
            else:
                result = agent.discover_code_change(args.ticket, sources, instructions=instructions,
                                                   lessons=args.lesson)
            result.update(commit=commit, omitted=omitted)
        else:
            sources = working if working is not None else _read_sources(args.root, args.files)
            result = agent.propose_code_change(instructions, sources,
                                               lessons=args.lesson)
        if args.answer_edit and args.test_edits and not result.get("comparison"):
            # Discard this private load. There is no graph receipt for
            # the instructor's example and its measured consequences.
            result["session_saved"] = False
            print("No confirmation saved. Retry the original question.", file=sys.stderr)
        elif args.save_session:
            _publish_session(agent, args.save_session, args.root)
            if args.answer_edit and args.test_edits:
                result["session_saved"] = True
        return result


def _explain_repair(nodes, edges, goal):
    candidates = edges[goal, "considers"]
    noun = "candidate" if len(candidates) == 1 else "candidates"
    print(f"  {len(candidates)} repair {noun}", file=sys.stderr)
    for receipt in edges[goal, "measured_by"]:
        facts = nodes[receipt]["attrs"]
        print(f"    Parent had {facts['passed']} passing and {facts['failed']} failing checks", file=sys.stderr)
        for check in edges[receipt, "reproduces"]:
            print(f"      Failed  {nodes[check]['attrs']['name']}", file=sys.stderr)
    for owner in candidates:
        for proof in edges[owner, "summarizes_record"]:
            facts = nodes[proof]["attrs"]
            print(f"    Lines {facts['attributes']} and {facts['reduction']} in {facts['example']} "
                  f"pair {facts['count']} and {facts['total']} with a count and sum.", file=sys.stderr)
            print(f"      {facts['factory']} returned {facts['record']} in "
                  f"{facts['failures']} failing checks. {facts['instruction']}", file=sys.stderr)
        for proof in edges[owner, "checks_record"]:
            step = nodes[proof]["attrs"]
            action = {"extend_set": "add a set member", "extend_list": "insert a list item",
                      "replace_pair": "replace a field and its value"}[step["rule"]]
            print(f"    Step {step['step']} would {action} in {step['record']}.{step['field']}. "
                  f"The check at line {step['caller']} raised at {step['rejection']}.", file=sys.stderr)
            print(f"      Matched {step['agreements']} in {step['example']}:{step['line']}.", file=sys.stderr)
        for proof in edges[owner, "aligns_rows"]:
            facts = nodes[proof]["attrs"]
            print(f"    {facts['check']} reported lengths {facts['widths']} for {facts['symbol']}. "
                  f"Trim row {facts['row']} by {facts['removed']} trailing "
                  f"{'space' if facts['removed'] == '1' else 'spaces'}.", file=sys.stderr)
        for proof in edges[owner, "matches_in_full"]:
            facts = nodes[proof]["attrs"]
            print(f"    Require full matches for {facts['family']} patterns in {facts['path']}", file=sys.stderr)
            for target in edges[proof, "updates_call"]:
                call = nodes[target]["attrs"]
                print(f"      {call['receiver']} on line {call['line']}, "
                      f"reached by a failing test {call['reached_by_failure']}", file=sys.stderr)
        for proof in edges[owner, "links_fields"]:
            facts = nodes[proof]["attrs"]
            print(f"    Match {facts['field']} by {facts['key']} using {facts['example']}:{facts['line']}",
                  file=sys.stderr)
            for binding in edges[proof, "reads_field"]:
                mapping = nodes[binding]["attrs"]
                positions = ", ".join(nodes[n]["attrs"]["line"] for n in edges[binding, "used_at"])
                print(f"      {mapping['identity']} uses positive integer {mapping['value']} "
                      f"on lines {positions}", file=sys.stderr)
        for proof in edges[owner, "matches_record"]:
            facts = nodes[proof]["attrs"]
            checks = "check" if facts["failures"] == "1" else "checks"
            fields = ", ".join(facts["agreements"].split(","))
            print(f"    Compare {facts['receiver']}.{facts['field']} with "
                  f"{facts['example']}:{facts['line']} after matching {fields}. "
                  f"{facts['failures']} failing {checks} reached rejection at line {facts['rejection']}.",
                  file=sys.stderr)
        for proof in edges[owner, "preserves_invariant"]:
            facts = nodes[proof]["attrs"]
            if facts["rule"] == "preserve_initial_field":
                print(f"    Capture {facts['value']} in {facts['path']} and compare it at each checkpoint",
                      file=sys.stderr)
        for proof in edges[owner, "transfers"]:
            if nodes[proof]["type"] == "CodeLoopGuard":
                loop = nodes[proof]["attrs"]
                print(f"    Skip condition from {loop['function']} in {loop['path']}:{loop['line']} "
                      f"uses {loop['collection']} and fields {loop['fields']}", file=sys.stderr)
        for proof in edges[owner, "adapts_repair"]:
            prior = nodes[proof]["attrs"]
            print(f"    Testing the expression from verified request {prior['request_id']}", file=sys.stderr)
        for receipt in edges[owner, "predicts"]:
            prediction = nodes[receipt]["attrs"]
            print(f"    {prediction['phase']}  {prediction['inputs']} unlabelled inputs", file=sys.stderr)
    reasons = Counter(nodes[r]["attrs"]["reason"] for c in candidates for r in edges[c, "rejected_by"]
                      if nodes[r]["type"] == "CodeRepairRejection")
    for reason, count in sorted(reasons.items()):
        print(f"    Withheld {count}  {reason.replace('_', ' ')}", file=sys.stderr)
    # Receipt nodes are inserted in execution order. A challenge can run
    # between a successful trial and confirmation of that same candidate.
    owners = {r: c for c in candidates for kind in ("screened_by", "measured_by") for r in edges[c, kind]}
    for receipt in sorted(owners, key=int):
        change = nodes[owners[receipt]]["attrs"]
        evidence = nodes[receipt]["attrs"]
        print(f"    {change['path']}:{change['line']}  {change['operation']}  "
              f"{evidence['phase']} {evidence['status']}  "
              f"({evidence['passed']} passed, {evidence['failed']} failed)", file=sys.stderr)
        if (evidence["phase"] == "candidate" and evidence["status"] == "improved"
                and change["operation"] not in {"linked_record_fields", "summarize_record"}):
            # Two candidates can pass on the same line. Give the reviewer
            # enough information to supply a distinguishing example.
            print(f"      Replacement  {change['replacement']!r}", file=sys.stderr)
        for check in edges[receipt, "regresses"]:
            print(f"      Regressed  {nodes[check]['attrs']['name']}", file=sys.stderr)
        for check in edges[receipt, "promotes"]:
            print(f"      Include in later screens  {nodes[check]['attrs']['name']}", file=sys.stderr)


def _pending_edits(count):
    noun = "edit" if str(count) == "1" else "edits"
    return f"{count} {noun} pending."


def explain(graph):
    """Display the native schedule as recorded, including a possible retry."""
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    edges = defaultdict(list)
    for edge in graph.get("edges", []):
        edges[edge["src"], edge["type"]].append(edge["tgt"])
    current = next((key for key, n in nodes.items() if n["type"] == "CodeChangeRequest"), None)
    for contract in edges[current, "requires_examples"]:
        facts = nodes[contract]["attrs"]
        print(f"  {facts['count']} integer examples for {facts['function']} in {facts['path']}", file=sys.stderr)
    for goal in edges[current, "diagnoses"]:
        _explain_repair(nodes, edges, goal)
    for question in edges[current, "asks_about"]:
        for proof in edges[question, "derived_from"]:
            if nodes[proof]["type"] == "CodeQuestionPattern":
                origin = nodes[proof]["attrs"]
                print(f"  Example {int(origin['template']) + 1} swaps fields {origin['fields']}. "
                      f"Trying that swap in argument {int(origin['argument']) + 1} of "
                      f"example {int(origin['base']) + 1}.", file=sys.stderr)
    positions = {}
    while edges[current, "next_obligation"]:
        current, = edges[current, "next_obligation"]
        positions[current] = len(positions) + 1
        file, = edges[current, "targets"]
        needs = sorted(positions[target] for target in edges[current, "depends_on_step"])
        detail = f"  [requires {', '.join(map(str, needs))}]" if needs else ""
        print(f"  {positions[current]}. {nodes[file]['attrs']['path']}  "
              f"{nodes[current]['attrs']['instruction']}{detail}", file=sys.stderr)
        for revision in edges[current, "reads"]:
            for observation in edges[revision, "observed"]:
                if nodes[observation]["type"] == "GuardRule":
                    rule = nodes[observation]["attrs"]
                    print(f"     Inferred {rule['name']} in the example  {rule['expression']}  "
                          f"[checks passed {rule['checks']}]", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeCollectionMembership":
                    rule = nodes[observation]["attrs"]
                    print(f"     Check {rule['selection']} by identity in {rule['collection']} "
                          f"when {rule['function']} starts", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeFieldRollback":
                    rule = nodes[observation]["attrs"]
                    print(f"     Restore {rule['keys']} from {rule['storage']} only while the fields "
                          f"match {rule['selection']} formatted with {rule['format']}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeMeteredRead":
                    rule = nodes[observation]["attrs"]
                    print(f"     Reuse {rule['example']} to check {rule['source']} before decoding. "
                          f"Charge {rule['size']} bytes before reading a leaf.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeInspectionCost":
                    rule = nodes[observation]["attrs"]
                    print(f"     Keep the {rule['call']} ceiling {rule['ceiling']} and subtract "
                          f"result {rule['cost_position']} from {rule['budget']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeReadBudget":
                    rule = nodes[observation]["attrs"]
                    unit = "site" if rule["reads"] == "1" else "sites"
                    print(f"     Guard {rule['reads']} read {unit} for {rule['source']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeIntervalSummary":
                    rule = nodes[observation]["attrs"]
                    print(f"     Count {rule['range']} once. Clip the final {rule['width']} "
                          f"at {rule['limit']} and skip points inside the interval.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeLoopSummary":
                    rule = nodes[observation]["attrs"]
                    print(f"     Use {rule['seed']} for {rule['parameter']} in the selection of "
                          f"{rule['collection']} on line {rule['line']}. Count and sum {rule['value']} "
                          f"on {rule['record']} using {rule['fields']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeListPosition":
                    rule = nodes[observation]["attrs"]
                    print(f"     Match list item {rule['position']} from line {rule['line']} "
                          f"at lines {rule['sites']}. {_pending_edits(rule['pending'])}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeWorkedLine":
                    rule = nodes[observation]["attrs"]
                    print(f"     Example on line {rule['line']} matches lines {rule['sites']}. "
                          f"{_pending_edits(rule['pending'])}", file=sys.stderr)
                    if rule["slots"]:
                        print(f"     Carry the bindings for {rule['slots']}.", file=sys.stderr)
                    if rule["family"]:
                        print(f"     Keep the qualified name family starting with {rule['family']}.", file=sys.stderr)
                    if rule.get("scope"):
                        print(f"     Only inside functions whose names contain the word {rule['scope']}.", file=sys.stderr)
                    if rule.get("selection") == "lines":
                        print("     Only the selected lines were considered.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeFieldCorrespondence":
                    rule = nodes[observation]["attrs"]
                    print(f"     Follow {rule['alias']} from {rule['source']}.{rule['field']} "
                          f"to {rule['peer']}.{rule['target']} on line {rule['line']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeBoundedVariant":
                    rule = nodes[observation]["attrs"]
                    print(f"     Add {rule['class']}.{rule['bounded']} with {rule['edges']} and "
                          f"{rule['leaf_bytes']}. Share {rule['worker']} with {rule['original']}.",
                          file=sys.stderr)
                elif nodes[observation]["type"] == "CodePointerOwner":
                    rule = nodes[observation]["attrs"]
                    print(f"     Keep {rule['pointer']} from {rule['element']} in "
                          f"{rule['state']}.{rule['field']} through move, release and cancellation. "
                          f"On lost capture use the same cancellation handler.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeCallComment":
                    rule = nodes[observation]["attrs"]
                    print(f"     Revise the comment on line {rule['line']} above {rule['call']} "
                          f"in {rule['owner']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeTransactionWriter":
                    rule = nodes[observation]["attrs"]
                    print(f"     {rule['store']}.{rule['transaction']} in {rule['path']} yields "
                          f"{rule['writer']}. Check the calls to {rule['stage']} and {rule['reject']}.",
                          file=sys.stderr)
                elif nodes[observation]["type"] == "CodeRollbackTest":
                    rule = nodes[observation]["attrs"]
                    print(f"     Reuse setup from {rule['from']}. Check {rule['pending']} before letting "
                          f"the same {rule['error']} leave the transaction.", file=sys.stderr)
                    if rule["table"]:
                        print(f"     Check one added key in {rule['table']} during the error and compare "
                              "the database contents after reopening.", file=sys.stderr)
                    print(f"     Reopen with {rule['reopen']} and compare {rule['version']} with "
                          "its starting value.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeCallText":
                    rule = nodes[observation]["attrs"]
                    unit = "segment" if rule["segments"] == "1" else "segments"
                    print(f"     {rule['function']} calls {rule['callee']} with {rule['keyword']} "
                          f"on line {rule['line']}  [{rule['segments']} literal {unit}, "
                          f"{rule['status']}]", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeMethodExtraction":
                    rule = nodes[observation]["attrs"]
                    print(f"     Move statements from {rule['first']} into {rule['worker']} "
                          f"and pass {rule['arguments'] or 'only self'}", file=sys.stderr)
                    if rule["repeat"]:
                        print(f"     Repeat the guarded lookup for {rule['repeat']}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeStateTransition":
                    rule = nodes[observation]["attrs"]
                    print(f"     Match {rule['expected']} to {rule['version']} and reuse "
                          f"{rule['writer']}({rule['arguments']})", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeParallelIndex":
                    rule = nodes[observation]["attrs"]
                    print(f"     Build {rule['index']} with {rule['projector']} using "
                          f"{rule['key']} {rule['iteration']}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeOrderedLookup":
                    rule = nodes[observation]["attrs"]
                    print(f"     Pair {rule['record']} with entries of {rule['index']} in the order of "
                          f"{rule['original']} before calling {rule['callee']}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeCallChoice":
                    rule = nodes[observation]["attrs"]
                    print(f"     Keep the call for {rule['assigned']} when {rule['guard']} is truthy "
                          f"and otherwise use {rule['fallback']}", file=sys.stderr)
    for node in nodes.values():
        if node["type"] == "CodeReschedule":
            attrs = node["attrs"]
            print(f"  Retried step {attrs['from']} at position {attrs['to']} "
                  f"({attrs['reason']}).", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--file", dest="files", action="append")
    sources.add_argument("--tracked", metavar="GLOB",
                         help="preview working edits across tracked source files, e.g. 'src/**/*.py'")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--repeat-edit", action="store_true",
                        help="preview further edits from one working line changed since --revision (default HEAD)")
    action.add_argument("--learn-edits", action="store_true",
                        help=f"teach the graph from working replacements in 1 to {MAX_PRACTICE_FILES} files, "
                             "optionally extending --lesson")
    action.add_argument("--compare-lessons", action="store_true",
                        help=f"compare learned changes across up to {MAX_COMPARISON_FILES} files using --test-edits "
                             "without supplying the operation or words (32 suite runs by default)")
    action.add_argument("--ask-edit", metavar="WORDS",
                        help="ask for a learned edit or sequence (sequences need --test-edits), "
                             "or name --lesson after one example to ask for a second")
    parser.add_argument("--infer-word", action="store_true",
                        help="fill one to three ? words in --ask-edit using source and --test-edits. "
                             "With --within, require one complete region reached by every failing test")
    parser.add_argument("--same-context", action="store_true",
                        help="with --infer-word, require each word to occur in the demonstrated syntax context")
    parser.add_argument("--require-frame", action="store_true",
                        help="require a site in a failing traceback with --compare-lessons or --infer-word. "
                             "For whole expressions require a reported range containing the expression")
    parser.add_argument("--rejected-keyword", action="store_true",
                        help="with --compare-lessons, read a Python keyword rejected before function entry. "
                             "Load a session to compare demonstrated uses of that keyword")
    parser.add_argument("--joint-keyword", action="store_true",
                        help="with --compare-lessons, test one learned edit for a keyword rejected at two "
                             "functions. Both edits must be necessary")
    parser.add_argument("--follow-keyword", action="store_true",
                        help="with --compare-lessons, follow one new rejection of the same keyword "
                             "when an unsuccessful edit forwards it to another function in the file")
    parser.add_argument("--compare-bindings", action="store_true",
                        help="with --trial-budget on one file, compare reached instructions with --within, "
                             "shared words for three gaps, or both kinds of lesson with --compare-lessons")
    parser.add_argument("--supply-edit", metavar="WORDS",
                        help="preview a learned prerequisite and the blocked --ask-edit together on one file")
    parser.add_argument("--describe-edit", metavar="WORDS",
                        help="teach an instruction alongside --learn-edits in a saved practice")
    action.add_argument("--answer-edit", nargs=2, metavar=("REQUEST", "CHOICE"),
                        help="answer one saved edit question with a displayed choice (carry, fixed, use, keep or group-N)")
    action.add_argument("--learn-function", type=Path, metavar="EXAMPLES.json",
                        help="teach a scalar function, comprehension or predicate. For a condition in a Python --file, "
                             "give --target-site or include observed results in the examples file. "
                             "Use threshold=true for one measured input at an addressed comparison. "
                             "For a collection, address a placeholder call with --target-site. "
                             "To test two to four collection functions together, supply a functions array "
                             "with --file and --test-edits.")
    action.add_argument("--recall-function", type=int, metavar="ID",
                        help="recheck and preview a confirmed function without teaching new examples")
    action.add_argument("--answer-function", type=_label, nargs=2, metavar=("REQUEST", "VALUE"),
                        help="answer a saved function question with an integer, true, false, a JSON array or an object")
    action.add_argument("--recall-edits", type=int, metavar="ID", action="append",
                        help="use a saved edit lesson on the named files (repeat to check agreement)")
    action.add_argument("--ticket", help="search eligible committed sources and preview a change")
    parser.add_argument("--unit", help="use auto for one change, repeated field moves, calculations or --within examples, "
                                       "or specify grammar kinds or a field, "
                                       "e.g. 'string|identifier', call/argument_list, "
                                       "call.function or function_definition.body/* for all body tokens")
    parser.add_argument("--heredoc", nargs=2, metavar=("DELIMITER", "LANGUAGE"),
                        help="read the single literal body marked by a quoted delimiter in each Bash file, "
                             "e.g. --heredoc PY python. Use positions in the original file")
    parser.add_argument("--from-commit", nargs=2, metavar=("REV", "NAME"),
                        help="teach --describe-edit from a declaration in a commit and its single parent, without "
                             "reading working files. Give a top-level name or Class.method. With --unit auto, "
                             "identify a named field by both spellings.")
    parser.add_argument("--teach-site", action="append", default=[], metavar="[PATH:]LINE[:BYTE]",
                        help="use only these working replacements as examples (repeatable)")
    parser.add_argument("--scope-answer", nargs=2, metavar=("REQUEST", "yes|no"),
                        help="answer whether the same change applies at the site in a saved --unit auto question")
    parser.add_argument("--teach-pair", action="append", nargs=2, default=[], metavar=("FIRST", "NEXT"),
                        help="mark two connected working edits in order (repeat for each demonstration)")
    parser.add_argument("--within", action="store_true",
                        help="teach or recall part of a larger unit. Use with --describe-edit and --ask-edit "
                             "to name a change inside the unit. Omit --unit to infer it. Review with --explain")
    parser.add_argument("--follow-rows", action="store_true",
                        help="look for a second insertion using corresponding rows already in one edited file")
    parser.add_argument("--follow-keys", action="store_true",
                        help="follow up to 16 changes using learned keys with exactly one distinct destination each")
    parser.add_argument("--follow-site", metavar="[PATH:]LINE[:BYTE]",
                        help="infer a follow-up edit from paired examples or matching lessons in --load-session")
    parser.add_argument("--target-site", action="append", default=[], metavar="[PATH:]LINE[:BYTE]",
                        help="limit predictions or require these positions in a passing joint change (repeatable)")
    parser.add_argument("--omit-site", action="append", default=[], metavar="[PATH:]LINE[:BYTE]",
                        help="leave this site out of one group approval without teaching an exception (repeatable)")
    parser.add_argument("--keep-line", type=lambda v: v if ":" in v else int(v), action="append",
                        default=[], metavar="[PATH:]N",
                        help="mark a counterexample (1-based, prefix sites with PATH: for multiple files)")
    action.add_argument("--clarify", type=int, metavar="ID", help="answer a previous search on the same corpus")
    action.add_argument("--replay", type=int, metavar="ID", help="rebind a saved plan to named files")
    action.add_argument("--record-checks", type=int, metavar="ID", help="compare reported checks for a proposal")
    parser.add_argument("--observations", type=Path,
                        help="JSON sources and runs or a function for --ask-edit, or both runs for --record-checks")
    parser.add_argument("--test-support", action="append", metavar="PATH",
                        help="stage a trusted .py file or package directory under --root for Python --test-edits. "
                             "Includes nested Python modules. Only --file or --tracked targets may change. Repeatable")
    parser.add_argument("--test-edits", action="append", type=Path, metavar="TEST_FILE",
                        help="check up to 55 versions per step with a trusted Python unittest file. "
                             "JavaScript and TypeScript previews also accept self-contained Node test files. "
                             "With --learn-function, compare up to eight collection programs twice. "
                             "With --within, ask about an exact insertion on a failing file. "
                             "Add --infer-word to read missing inputs from a region reached by the failures. "
                             "With --answer-edit REQUEST use, require the proposed second example to pass")
    action.add_argument("--sequence-edits", type=Path, metavar="FILE",
                        help="preview lessons from a JSON array across the supplied files with one --test-edits suite, "
                             "retaining the scope taught by --within")
    action.add_argument("--teach-sequence", nargs=2, metavar=("REQUEST", "PHRASE"),
                        help="name a checked preview in the loaded session, then save the resulting routine")
    action.add_argument("--ask-sequence", metavar="PHRASE",
                        help="test a taught sequence on the supplied files with --test-edits")
    parser.add_argument("--routine", type=int, metavar="ID",
                        help="add to an existing routine or ask for one by ID")
    parser.add_argument("--allow-reordering", action="store_true",
                        help="use observed order and retry blocked steps in --sequence-edits, up to 36 attempts")
    parser.add_argument("--check-together", action="store_true",
                        help="test two --sequence-edits lessons jointly, using failed checks to compare up to six sites")
    parser.add_argument("--proposal-json", type=Path, help="reviewed ticket response to verify with --record-checks")
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument("--verify-test", action="append", metavar="MODULE.CLASS.METHOD",
                              help="run a trusted unittest after reviewing a saved proposal (repeatable, Linux only)")
    verification.add_argument("--verify-suite", type=Path, action="append", default=[], metavar="FILE.py",
                              help="verify with all local unittest methods in this trusted file (repeatable, Linux)")
    verification.add_argument("--verify-pytest", type=Path, action="append", default=[], metavar="FILE.py",
                              help="verify with this trusted pytest file (repeatable, Linux)")
    verification.add_argument("--verify-examples", type=Path, metavar="PATH",
                              help="check a reviewed proposal with trusted labelled JSON examples (Linux only)")
    parser.add_argument("--verify-test-file", action="append", type=Path, default=[], metavar="PATH",
                        help="load this trusted .py file for selected verification methods (repeatable)")
    parser.add_argument("--python-root", help="import from this relative directory for Python repair or verification")
    parser.add_argument("--load-session", type=Path, help="read a trusted local Ocelot checkpoint")
    parser.add_argument("--save-session", type=Path, help="create a new private checkpoint outside --root")
    parser.add_argument("--prepend", action="store_true", help="place the answer before previous explicit guidance")
    parser.add_argument("--lesson", type=int, action="append", default=[], help="reuse a saved lesson by ID")
    parser.add_argument("--revision", help="HEAD or a commit ID for searches and working edits (default HEAD)")
    parser.add_argument("--repair", action="store_true",
                        help="preview one Python repair from the requested ticket")
    parser.add_argument("--repair-from", type=int, metavar="ID",
                        help="consider a verified return expression on new failing checks")
    parser.add_argument("--detail", help="add evidence to a saved unanswered ticket with --repair --clarify")
    evidence = parser.add_mutually_exclusive_group()
    evidence.add_argument("--repair-test", action="append", metavar="MODULE.CLASS.METHOD",
                          help="run this trusted unittest on disposable snapshots (repeatable, Linux only)")
    evidence.add_argument("--repair-suite", type=Path, action="append", metavar="FILE.py",
                          help="run all local unittest methods in this trusted file (repeatable, Linux)")
    evidence.add_argument("--repair-pytest", type=Path, action="append", metavar="FILE.py",
                          help="run this trusted pytest file using the installed pytest package (repeatable, Linux)")
    parser.add_argument("--repair-records", action="store_true",
                        help="let the editor read supplied tests to match rejected fields or derive record properties")
    parser.add_argument("--tests-at", metavar="REV",
                        help="read explicitly named trusted suite or pytest files from this Git commit")
    evidence.add_argument("--repair-examples", type=Path, metavar="PATH",
                          help="run trusted JSON examples of a Python function (Linux only)")
    parser.add_argument("--answer-json", metavar="VALUE",
                        help="label the input in a saved question using this expected JSON result")
    parser.add_argument("--repair-control", action="append", default=[], metavar="MODULE.CLASS.METHOD",
                        help="include this trusted control in full checks and promote failures (repeatable)")
    parser.add_argument("--repair-test-file", type=Path, action="append", default=[], metavar="PATH",
                        help="add a trusted .py module for selected tests outside the Git snapshot (repeatable)")
    parser.add_argument("--trial-budget", type=int,
                        help="limit checks to 2–256. With --infer-word allow competing inputs and count all suite runs")
    instruction = parser.add_mutually_exclusive_group()
    instruction.add_argument("--instruction", action="append")
    instruction.add_argument("--instructions-file", type=Path)
    instruction.add_argument("--plan", type=Path, help="JSON file of block lessons and steps or goals")
    parser.add_argument("--explain", action="store_true",
                        help="show the native schedule, dependencies and inferred conditions on stderr")
    parser.add_argument("--json", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="get Ozagia review pins")
    mode.add_argument("--apply", action="store_true", help="apply one reviewed file")
    parser.add_argument("--base-sha256")
    parser.add_argument("--review")
    args = parser.parse_args(argv)
    search = args.ticket is not None or args.clarify is not None
    sequence = args.sequence_edits is not None or args.ask_sequence is not None
    practice = (args.learn_edits or args.recall_edits is not None or args.answer_edit is not None
                or args.ask_edit is not None or args.compare_lessons or sequence)
    if args.heredoc is not None and (not practice or sequence or args.test_edits or args.answer_edit
                                     or args.supply_edit is not None or args.observations):
        parser.error("--heredoc needs --learn-edits, --recall-edits or --ask-edit without tests or observations")
    if args.from_commit is not None and (
            not args.learn_edits or len(args.files or ()) != 1 or args.describe_edit is None or args.tracked is not None
            or args.heredoc or args.revision is not None or args.unit not in (None, "auto") or args.teach_site
            or args.target_site or (args.within and args.unit == "auto")
            or args.teach_pair or args.follow_site or args.follow_keys or args.follow_rows or args.scope_answer
            or args.keep_line or args.observations or args.test_edits):
        parser.error("--from-commit REV NAME needs --learn-edits, --describe-edit and one --file "
                     "with optional --unit auto alone and no other inputs or site selection")
    if args.tracked is not None:
        if not practice:
            parser.error("--tracked needs a working edit lesson, recall, instruction or answer")
        try:
            args.files = tracked_paths(args.root, args.tracked)
        except (OSError, TimeoutError, ValueError) as exc:
            parser.error(str(exc))
    if args.test_support and (not args.test_edits or not args.files or any(
            not name.endswith(".py") for name in args.files)):
        parser.error("--test-support needs --test-edits with Python source files")
    test_limit = MAX_COMPARISON_FILES if args.compare_lessons else 16
    if args.test_edits and len(args.files or ()) > test_limit:
        parser.error(f"--test-edits accepts at most {test_limit} files")
    if args.routine is not None and args.ask_sequence is None and args.teach_sequence is None:
        parser.error("--routine needs --ask-sequence or --teach-sequence")
    if args.describe_edit is not None and not args.learn_edits:
        parser.error("--describe-edit needs --learn-edits")
    if args.scope_answer and (not args.learn_edits or not args.load_session or args.unit != "auto"
                              or args.within or args.describe_edit is not None or args.scope_answer[1] not in ("yes", "no")):
        parser.error("--scope-answer REQUEST yes|no needs --load-session and --learn-edits --unit auto")
    if args.supply_edit is not None and (args.ask_edit is None or len(args.files or ()) != 1
                                         or args.keep_line or args.unit is not None):
        parser.error("--supply-edit needs --ask-edit and one --file without --keep-line or --unit")
    if args.joint_keyword and args.follow_keyword:
        parser.error("choose --joint-keyword or --follow-keyword")
    args.rejected_keyword = args.rejected_keyword or args.joint_keyword or args.follow_keyword
    if args.rejected_keyword and (not args.compare_lessons or len(args.files or ()) != 1
                                  or args.compare_bindings or args.require_frame or args.within):
        parser.error("--rejected-keyword, --follow-keyword and --joint-keyword need --compare-lessons on one file "
                     "without other evidence modes")
    if args.compare_lessons and (not (args.load_session or args.rejected_keyword)
                                 or not args.test_edits or not args.files or args.unit
                                 or args.target_site or args.keep_line or args.lesson):
        parser.error("--compare-lessons needs --load-session, --file or --tracked and --test-edits without sites or a lesson")
    if args.same_context and not (args.infer_word or (args.compare_lessons and args.compare_bindings)):
        parser.error("--same-context needs --infer-word or --compare-lessons with --compare-bindings")
    if args.require_frame and not (args.infer_word or args.compare_lessons):
        parser.error("--require-frame needs --infer-word or --compare-lessons")
    if args.compare_bindings and (not (args.infer_word or args.compare_lessons) or args.trial_budget is None
                                  or len(args.files or ()) != 1):
        parser.error("--compare-bindings needs --infer-word or --compare-lessons, --trial-budget and one file")
    if args.infer_word and (not args.ask_edit or not args.test_edits or len(args.files or ()) != 1
                            or args.unit or args.target_site or args.keep_line or args.lesson):
        parser.error("--infer-word needs --ask-edit, one --file and --test-edits without a unit, sites or lessons")
    if args.ask_edit is not None and not args.load_session:
        parser.error("--ask-edit needs --load-session")
    if args.allow_reordering and args.sequence_edits is None:
        parser.error("--allow-reordering needs --sequence-edits")
    if args.check_together and (args.sequence_edits is None or args.allow_reordering):
        parser.error("--check-together needs --sequence-edits without --allow-reordering")
    if sequence and (not args.load_session or not args.test_edits or args.lesson or args.keep_line or args.unit):
        option = "--ask-sequence" if args.ask_sequence is not None else "--sequence-edits"
        parser.error(f"{option} needs --load-session and --test-edits without --lesson, --keep-line or --unit")
    if args.test_edits and args.answer_edit and args.answer_edit[1] != "use":
        parser.error("--test-edits needs use to check a suggested second example")
    if args.test_edits and args.learn_function:
        if not args.files or args.lesson or args.observations:
            parser.error("--test-edits with --learn-function needs one --file and a fresh lesson")
    elif args.test_edits and (not args.files or args.observations or args.supply_edit is not None
                            or (args.target_site and not sequence and (args.ask_edit is None or args.lesson))
                            or (args.ask_edit is None and not args.answer_edit and not args.compare_lessons and not sequence
                            and len(args.recall_edits or ()) != 1)):
        parser.error("--test-edits needs --file and --ask-edit, --recall-edits ID, --answer-edit REQUEST use, "
                     "--sequence-edits, --ask-sequence or --compare-lessons")
    function = args.learn_function or args.answer_function or args.recall_function is not None
    if args.omit_site and (not args.answer_edit or not args.answer_edit[1].startswith("group-")):
        parser.error("--omit-site needs --answer-edit REQUEST group-N")
    if args.answer_edit and (not args.load_session or args.lesson or args.keep_line or args.unit is not None):
        parser.error("--answer-edit REQUEST CHOICE needs --load-session without --lesson, --keep-line or --unit")
    if args.recall_function is not None and (not args.load_session or args.lesson):
        parser.error("--recall-function ID needs --load-session without --lesson")
    if args.answer_function and (not args.load_session or args.lesson):
        parser.error("--answer-function REQUEST VALUE needs --load-session and no --lesson")
    if args.unit is not None and not practice:
        parser.error("--unit needs --learn-edits, --ask-edit or --recall-edits")
    if args.within and ((not args.learn_edits and args.ask_edit is None and not args.compare_lessons
                         and len(args.recall_edits or ()) != 1)
                        or args.keep_line or args.observations or args.supply_edit):
        parser.error("--within needs --learn-edits, --ask-edit or a single --recall-edits ID and no --keep-line")
    if args.follow_rows and (not args.learn_edits or len(args.files or ()) != 1 or args.teach_pair
                             or args.follow_site or args.follow_keys or args.lesson or args.keep_line or args.within
                             or args.unit is not None or args.heredoc or args.teach_site or args.target_site
                             or args.describe_edit is not None):
        parser.error("--follow-rows needs --learn-edits with one file and no lessons, positions or unit")
    if args.follow_keys and (not args.learn_edits or not args.load_session or args.teach_pair or args.follow_site
                             or args.lesson or args.target_site or args.teach_site or args.keep_line):
        parser.error("--follow-keys needs --learn-edits and --load-session without a lesson or positions")
    if args.teach_pair or args.follow_site is not None:
        if not args.learn_edits or args.teach_site:
            parser.error("--teach-pair and --follow-site need --learn-edits without --teach-site")
        if args.follow_site is not None and not (args.teach_pair or args.load_session):
            parser.error("--follow-site needs --teach-pair or --load-session")
        if args.target_site and args.follow_site is None:
            parser.error("use --follow-site to apply paired examples")
    if args.teach_site and not args.learn_edits:
        parser.error("--teach-site needs --learn-edits")
    if args.target_site and function:
        if len(args.target_site) != 1 or not args.files:
            parser.error("a condition or placeholder needs one --target-site and one --file")
    elif args.target_site and not (sequence or args.learn_edits or args.recall_edits is not None
                                   or args.ask_edit is not None):
        parser.error("--target-site needs --learn-edits, --ask-edit, --recall-edits, joint checks or a function")
    if args.keep_line and not practice:
        parser.error("--keep-line needs --learn-edits, --ask-edit or --recall-edits")
    session = args.load_session or args.save_session
    guided = args.instruction or args.instructions_file or args.plan
    checks = args.repair_test or args.repair_examples or args.repair_suite or args.repair_pytest
    verify_checks = args.verify_test or args.verify_examples or args.verify_suite or args.verify_pytest
    if args.repair and (not search or guided or args.lesson or args.prepend):
        parser.error("--repair needs --ticket or --clarify without instructions, lessons or --prepend")
    if args.repair_from is not None and (not args.load_session or not args.repair or not checks):
        parser.error("--repair-from needs --load-session, --repair and fresh tests or examples")
    if args.detail is not None and (not args.repair or args.clarify is None or not args.detail.strip()):
        parser.error("--detail needs --repair --clarify and nonempty evidence")
    if checks and not args.repair:
        parser.error("repair checks need --repair")
    if args.repair_records and (not (args.repair_suite or args.repair_pytest) or args.repair_from is not None):
        parser.error("--repair-records needs --repair-suite or --repair-pytest without --repair-from")
    if args.tests_at is not None and not (args.repair_suite or args.repair_pytest
                                          or args.verify_suite or args.verify_pytest):
        parser.error("--tests-at needs explicit suite or pytest files")
    if args.answer_json is not None and (args.clarify is None or not args.repair_examples):
        parser.error("--answer-json needs --clarify and the original --repair-examples")
    if args.repair and args.clarify is not None and not (args.detail or checks):
        parser.error("clarifying a repair needs --detail or fresh repair checks")
    if args.repair_test_file and not args.repair_test:
        parser.error("--repair-test-file needs at least one --repair-test")
    if args.repair_control and not args.repair_test:
        parser.error("--repair-control needs at least one --repair-test")
    if (args.trial_budget is not None and
            (not (checks or args.infer_word or args.compare_lessons) or not 2 <= args.trial_budget <= 256)):
        parser.error("--trial-budget needs a trusted check and a value from 2 to 256")
    if (args.prepare or args.apply) and (search or session):
        parser.error("repository searches and sessions cannot prepare or apply writes")
    if (args.clarify is not None or args.replay is not None or args.lesson
            or args.record_checks is not None) and not args.load_session:
        parser.error("saved IDs require --load-session")
    if args.prepend and (args.clarify is None or args.lesson):
        parser.error("--prepend needs --clarify and keeps the previous lesson selection")
    if args.repeat_edit and (len(args.files or []) != 1 or args.plan or args.instructions_file or args.lesson
                             or len(args.instruction or []) > 1 or args.prepare or args.apply):
        parser.error("--repeat-edit previews one --file with an optional --instruction for scope")
    if practice and (not args.files or guided or args.prepare or args.apply
                     or len(args.lesson) > 1):
        parser.error("preview working examples with --file, no instructions or writes and at most one lesson")
    if function and (len(args.files or []) > 1 or guided or args.prepare or args.apply or len(args.lesson) > 1):
        parser.error("preview a function with at most one --file and at most one lesson")
    if args.recall_edits is not None and (not args.load_session or args.lesson):
        parser.error("--recall-edits ID needs --load-session without --lesson")
    if args.revision is not None and not (search or args.repeat_edit or args.learn_edits):
        parser.error("--revision needs --ticket, --clarify, --repeat-edit or --learn-edits")
    if args.verify_test_file and not args.verify_test:
        parser.error("--verify-test-file needs at least one --verify-test")
    if args.python_root is not None and (not args.python_root or not (args.proposal_json or checks)):
        parser.error("--python-root needs repair checks or a reviewed --proposal-json")
    if args.proposal_json is not None:
        if args.record_checks is None or not verify_checks or args.observations is not None:
            parser.error("--proposal-json needs --record-checks and one form of local verification")
    elif verify_checks:
        parser.error("local verification needs --proposal-json")
    elif args.ask_edit is not None and args.observations is not None:
        if args.target_site or args.supply_edit is not None:
            parser.error("use --observations with --ask-edit without --target-site or --supply-edit")
    elif (args.observations is not None) != (args.record_checks is not None):
        parser.error("use --record-checks with --observations or a reviewed --proposal-json")
    if args.teach_sequence is not None:
        if not args.load_session or not args.save_session or guided or args.files or args.lesson or args.explain:
            parser.error("--teach-sequence needs --load-session and --save-session without edit options")
    elif args.record_checks is not None:
        if (args.files and args.proposal_json is None) or guided or args.lesson or args.explain or not args.save_session:
            parser.error("record observations with --save-session and no edit options")
    elif args.replay is not None:
        if not args.files or guided or args.lesson:
            parser.error("supply --file for replay, without new instructions or lessons")
    elif (not practice and not function and not args.repeat_edit and args.ticket is None
          and not args.repair and (not guided or (not args.files and not search))):
        parser.error("supply instructions with --file or --clarify, or use --ticket")
    if (args.prepare or args.apply) and len(args.files) != 1:
        parser.error("prepare or apply exactly one file per reviewed transaction")
    if args.apply and not (args.base_sha256 and args.review):
        parser.error("--apply needs --base-sha256 and --review from --prepare")
    if not args.apply and (args.base_sha256 or args.review):
        parser.error("review pins only apply to --apply")
    try:
        instructions = "\n".join(args.instruction) if args.instruction else None
        if args.instructions_file:
            instructions = args.instructions_file.read_text(encoding="utf-8")
        if args.plan:
            from domains.repository_coding import plan_text

            with args.plan.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError("JSON plan exceeds 64 KiB")
            instructions = plan_text(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object))
        if args.repeat_edit:
            result = _repeat_edit(args, instructions)
        elif session or practice or function:
            result = _session_preview(args, instructions)
        elif args.ticket is not None:
            from domains.repository_coding import discover

            commit, sources, omitted = read_commit(args.root, args.revision or "HEAD", args.files, include_html=True)
            result = _repair(args, sources) if args.repair else discover(args.ticket, sources, instructions=instructions)
            result.update(commit=commit, omitted=omitted)
        elif args.prepare or args.apply:
            result = reviewed_edit(args.root.resolve(), args.files[0], instructions,
                                   base_sha256=args.base_sha256, review=args.review,
                                   apply=args.apply)
        else:
            result = preview(args.root, args.files, instructions)
    except ImportError as exc:
        if practice:
            parser.error(f"install the native substrate and parsers from requirements-dev.txt ({exc})")
        if session or function:
            parser.error(f"the agent session needs the native substrate ({exc})")
        parser.error(f"install Ozagia for --prepare and --apply ({exc})")
    except (OSError, ValueError, TimeoutError) as exc:
        parser.error(str(exc))
    if args.teach_sequence is not None:
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] == "accepted" and result["pattern"] in ("need_examples", "supported") else 2
    if args.record_checks is not None:
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] in ("improved", "preservation_only") else 2
    if args.save_session and not args.json and result.get("session_saved", True):
        print(f"Request {result['request_id']} · lessons {result['lesson_ids']}", file=sys.stderr)
    if function:
        if args.explain or not args.json:
            if checks := result.get("checks"):
                print(f"Tests · {checks['status']} · {checks.get('runs', 0)} runs", file=sys.stderr)
                if args.explain:
                    for item in checks.get("outcomes", []):
                        change = item["change"]
                        print(f"  {change['status']} · fixed {len(change['fixed'])} · "
                              f"regressed {len(change['regressed'])} · {item['inline']}", file=sys.stderr)
            if "functions" in result:
                print(f"{result['status']} · {result['combinations']} combinations", file=sys.stderr)
                for item in result["functions"]:
                    if question := item["question"]:
                        print(f"What should {item['name']} return for {json.dumps(question['inputs'])}?",
                              file=sys.stderr)
        if "functions" in result:
            print(json.dumps(result) if args.json else result["patch"], end="\n" if args.json else "")
            return 0 if result["status"] == "draft" else 2
        if args.explain or not args.json:
            search = result["search"] or {}
            if layout := result.get("collection"):
                print(f"Record {layout['record']} · {json.dumps(layout['fields'])}", file=sys.stderr)
            if result["status"] == "recalled":
                print(f"Recalled request {result['previous_request']} · rechecked {result['validation']['count']} "
                      "examples · no new search", file=sys.stderr)
            else:
                print(f"{result['status']} · {search.get('tested', 0)} candidates · "
                      f"called {result['called']} · reusable {result['reusable']}", file=sys.stderr)
            if result["status"] == "need_confirmation":
                print("Supply a fresh example with --learn-function and --lesson to confirm the saved calculation.",
                      file=sys.stderr)
            if result["status"] == "need_fresh_observations":
                print("Measured comparisons and observed condition searches need fresh readings.", file=sys.stderr)
            if result["status"] == "need_both_outputs":
                print("Supply at least one accepted and one rejected integer reading.", file=sys.stderr)
            if result.get("cuts"):
                print(f"Testing representative comparisons at {result['cuts']}.", file=sys.stderr)
            question = result.get("question")
            if question:
                point = json.dumps(question["inputs"], sort_keys=True)
                print(f"What should {result['name']} return for {point}? "
                      "Give that input and its expected output as another example.", file=sys.stderr)
                if args.save_session:
                    values = json.dumps([v for v, _ in question["answers"]])
                    print(f"Possible results include {values}. To answer, load this saved session and use "
                          f"--answer-function {result['request_id']} VALUE.", file=sys.stderr)
                if args.explain:
                    kind = "representative" if result.get("cuts") else "distinct"
                    lead = "One candidate returns" if question.get("collection") else "The draft returns"
                    print(f"{lead} {question['draft']}. "
                          f"{question['behaviours']} {kind} behaviours fit the examples.", file=sys.stderr)
            if location := result.get("location"):
                print(f"Condition search · {location['status']} · {len(location['candidates'])} with the given names",
                      file=sys.stderr)
                for key, label in (("matches", "Observed results"), ("existing", "Intended results")):
                    if location[key]:
                        print(label, *map(_edit_site, location[key]), file=sys.stderr)
                if coverage := location.get("coverage"):
                    print(f"Paired examples cover {coverage['covered']} of {coverage['required']} orderings.",
                          file=sys.stderr)
                    if coverage["extra_literal"]:
                        print("The condition also compares a literal outside choices.", file=sys.stderr)
                if location["status"] == "need_agreement":
                    print("Include a decision to preserve, or cover every ordering and tie for a reversal.",
                          file=sys.stderr)
                if location["status"] == "need_failure":
                    print("Show a current result that should change on the same inputs.", file=sys.stderr)
                if location["status"] in {"ambiguous_condition", "possible_current_result"}:
                    print("Review the locations. To identify one directly, omit observed and use --target-site.",
                          file=sys.stderr)
            if args.files and result.get("baseline") is not None:
                failed = result["baseline"]["failed"]
                print(f"{result['file_status']} · original failed example indices {failed}", file=sys.stderr)
        text = result["patch"] if args.files else result["source"]
        print(json.dumps(result) if args.json else text or "", end="\n" if args.json else "")
        if result.get("question"):
            return 2
        if args.files:
            return 0 if result["file_status"] in ("unchanged", "preview") else 2
        return 0 if result["source"] else 2
    if practice:
        if args.explain or not args.json:
            print(f"Pattern {result['pattern']} · given lines {result['given']} · "
                  f"suggested lines {result['changed']}", file=sys.stderr)
            if example := result.get("example"):
                if example["status"] == "selected":
                    print(f"Teaching {example['name']} in {example['path']} from "
                          f"{example['parent'][:8]} line {example['original']['line']} and "
                          f"{example['commit'][:8]} line {example['revised']['line']}.", file=sys.stderr)
                    if example.get("compiler_scope"):
                        print("A historical module did not compile. Compiler evidence covers the complete definition "
                              "on each side only.", file=sys.stderr)
                    if role := example.get("field"):
                        print(f"The whole change is in {example['unit']}.{role}.", file=sys.stderr)
                elif example.get("declaration"):
                    print("No example learned. Name both spellings of one changed grammar field "
                          "or omit --unit auto to teach the full declaration.", file=sys.stderr)
                elif example["status"] == "unreadable_declaration":
                    print("No example learned. The historical source could not be checked for this declaration.",
                          file=sys.stderr)
                else:
                    print(f"No example learned for {example['name']}. Select one changed declaration with "
                          "the same name and kind on both sides. Qualify a method with its class.", file=sys.stderr)
            if args.require_frame:
                print("Requiring a changed site in a failing test's traceback.", file=sys.stderr)
                if result["pattern"] == "no_frame":
                    print("No failing traceback entered the supplied source files.", file=sys.stderr)
            if report := result.get("lesson_comparison"):
                print(f"Eligible lessons {report['eligible']} of {report['total']} · {report['runs']} suite runs · "
                      f"{report['status']}", file=sys.stderr)
                if report["status"] == "over_budget":
                    print(f"Full comparison needs a budget of {report['upper_bound']} suite runs.", file=sys.stderr)
                if report["status"] == "ambiguous":
                    print("Several changes passed. Supply a check that distinguishes them.", file=sys.stderr)
                if later := report.get("next_rejection"):
                    earlier = report["first"]["rejected_keyword"]
                    print(f"The edit to {earlier['name']} exposed a rejection at {later['name']} "
                          f"in the intermediate version on line {later['line']}.", file=sys.stderr)
                    if failed := report.get("intermediate_failures"):
                        print(f"Checks still or newly failing with the caller edit alone · {len(failed)}",
                              file=sys.stderr)
                rejected = report.get("rejected_keyword")
                for observed in ((earlier, later) if later else (rejected,)):
                    if observed and observed.get("unpacked"):
                        print(f"Unpacked calls verified the function only at {observed['name']}. "
                              f"Checks · {', '.join(observed['unpacked'])}", file=sys.stderr)
                if rejected:
                    owners = rejected.get("owners") or [(rejected["name"], rejected["line"])]
                    for func, line in owners:
                        print(f"Rejected keyword {rejected['keyword']} at {rejected['path']}:{line} "
                              f"in {func}.", file=sys.stderr)
                    if report["status"] == "no_lessons":
                        print("Show how to add a parameter and use it in the body.", file=sys.stderr)
                if report["status"] == "single_suffices":
                    print("One change already passed. The tests do not require both changes.", file=sys.stderr)
                if report["status"] == "no_rejected_keyword":
                    scope = "two functions" if args.joint_keyword else "one function"
                    print(f"The failures did not establish one unsupported keyword at {scope}.", file=sys.stderr)
                if report["status"] == "no_coverage":
                    print("Coverage did not establish a file reached by all failures.", file=sys.stderr)
                if args.explain:
                    if report["paths"]:
                        print("Files reached by all failures ·", *report["paths"], file=sys.stderr)
                    for skipped in report["excluded"]:
                        print(f"  Lesson {skipped['lesson_id']} excluded · {skipped['reason']}", file=sys.stderr)
                    for slot in report.get("planned", []):
                        cost = "unknown cost" if slot["runs"] is None else f"up to {slot['runs']} extra runs"
                        print(f"  {slot['request']} · {slot['status']} · {cost}", file=sys.stderr)
                    for alternative in report["alternatives"]:
                        name = alternative["instruction"] or alternative["request"]
                        print(f"  {name} · {alternative['status']} · {alternative['runs']} runs", file=sys.stderr)
                if report.get("chosen") is not None:
                    location = result["completion"]["location"]
                    if rejected and location.get("members"):
                        for part in location["members"]:
                            print(f"Selected instruction for {part['owner'][0]} · {part['word']}", file=sys.stderr)
                    else:
                        print(f"Selected instruction · {result['instruction']}", file=sys.stderr)
                    if rejected:
                        for part in location.get("members", [location]):
                            print(f"Suggested change starts at line {part['lines'][0]}.", file=sys.stderr)
                            if option := part.get("parameter"):
                                expression = rejected["keyword"]
                                if helper := option.get("helper"):
                                    expression = f"{helper}({expression})"
                                print(f"Use {expression} in place of {option['default']} and keep "
                                      f"{option['default']} as the default.", file=sys.stderr)
                            if flow := part.get("forwarding"):
                                print(f"Pass {rejected['keyword']} to {flow['receiver']} after {flow['after']}.",
                                      file=sys.stderr)
                    elif location.get("owner"):
                        _explain_signature(location)
                    else:
                        path = location.get("path", result.get("path"))
                        print(f"Reached statement · {path}:{location['lines'][0]}", file=sys.stderr)
            elif completion := result.get("completion"):
                if shared := completion.get("shared"):
                    position = shared["index"] + 1
                    if shared["selected"] is not None:
                        print(f"Word {position} carried through the edit · {shared['selected']}", file=sys.stderr)
                    elif bindings := completion.get("bindings"):
                        print(f"Comparing {len(bindings)} values of word {position}", file=sys.stderr)
                        if args.explain:
                            for binding in bindings:
                                print(f"  {binding['word']} · {binding['status']}", file=sys.stderr)
                    elif shared["count"]:
                        choices = ", ".join(shared["candidates"])
                        more = shared["count"] - len(shared["candidates"])
                        suffix = f" and {more} more" if more else ""
                        print(f"Supply word {position} in --ask-edit · {choices}{suffix}", file=sys.stderr)
                    else:
                        print("No common input pair observed across the failures.", file=sys.stderr)
                if pool := completion.get("pool"):
                    print(f"Words in the demonstrated context · {pool['eligible']} of {pool['available']}",
                          file=sys.stderr)
                options = completion["words"] or completion.get("count")
                label = f"Possible words {options}" if options else "Word search"
                if args.within:
                    label = f"Candidate regions {completion['count']}"
                    if completion["status"] == "too_many_regions":
                        print("More than eight reached regions. Supply another word or check.", file=sys.stderr)
                    elif completion["status"] == "ambiguous_region":
                        if args.compare_bindings:
                            print("Several reached regions give the same instruction.", file=sys.stderr)
                        else:
                            print("Use --compare-bindings with --trial-budget to try distinct reached instructions.",
                                  file=sys.stderr)
                elif completion.get("inputs"):
                    label = f"Word pairs {len(completion['inputs'])}"
                print(f"{label} · {completion['runs']} suite runs · {completion['status']}", file=sys.stderr)
                if (bound := completion.get("upper_bound")) is not None:
                    print(f"Full comparison · at most {bound:g} suite runs including the original", file=sys.stderr)
                    if completion["status"] == "ambiguous_input" and bound <= 256:
                        print(f"Use --trial-budget {bound:g} to compare all possible inputs.", file=sys.stderr)
                if args.explain:
                    if location := completion.get("location"):
                        if location.get("owner"):
                            _explain_signature(location)
                        elif args.within:
                            witnessed = location.get("lines") or location.get("candidates", [])
                            print(f"  {location['failed']} failures · candidate lines {witnessed}", file=sys.stderr)
                        elif "word" in location:
                            print(f"  Input {location['word']} · {location['failed']} failures · "
                                  f"lines {location['lines']}", file=sys.stderr)
                        elif location["candidates"]:
                            print(f"  Possible inputs {location['candidates']}", file=sys.stderr)
                    for i, outcome in enumerate(completion.get("outcomes", ())):
                        source = completion.get("inputs")
                        context = completion.get("carried")
                        pair = f"{source[i]} → " if source else ""
                        label = f"{context[i]} · " if context else ""
                        print(f"  {label}{pair}{completion['words'][i]} · {outcome}", file=sys.stderr)
                if completion.get("chosen") is not None:
                    print(f"Completed instruction · {result['instruction']}", file=sys.stderr)
                else:
                    print("Name more of the inputs or review the examples and tests." if args.within else
                          "Supply the intended word explicitly or review the lesson and tests.", file=sys.stderr)
            if result.get("calculations"):
                print("Confirmed functions that explain the edits", *result["calculations"], file=sys.stderr)
            for report in result.get("refutations", ()):
                failed = report["regressed"] + report["still_failing"]
                print(f"Check report {report['comparison_id']} rules out this change. "
                      "Review the evidence for", *failed, file=sys.stderr)
            if effect := result.get("effect"):
                print(f"{effect['name']} · {len(effect['tested'])} alternatives checked · "
                      f"{len(effect['matches'])} matched · {effect['status']}", file=sys.stderr)
            if checks := result.get("checks"):
                if args.answer_edit and result.get("answered_site"):
                    print(f"Only changes including the approved edit at {_edit_site(result['answered_site'])} "
                          "can match.", file=sys.stderr)
                size = len(checks["tested"])
                label = "For the selected word · " if result.get("completion") else ""
                print(f"{label}{size} version{'s' if size != 1 else ''} tested · "
                      f"{len(checks['matches'])} matched · {checks['status']}", file=sys.stderr)
                for item in checks.get("unchanged_outcomes", ()):
                    count = item["comparisons"]
                    print(f"Testing the edit at {_edit_site(item['site'])} left all outcomes unchanged "
                          f"in {count} comparison{'s' if count != 1 else ''}. "
                          "Add a check for this site to establish whether it needs the change.", file=sys.stderr)
                    if probe := item.get("probe"):
                        inputs = ", ".join(f"{k}={v}" for k, v in sorted(probe["inputs"].items()))
                        choices = " or ".join(map(str, probe["outputs"]))
                        print(f"What should {probe['function']} return for {inputs}? "
                              f"The original and this edit alone predict different results ({choices}).",
                              file=sys.stderr)
            if result.get("method") == "sequence":
                if routine := result.get("routine"):
                    if "routine_id" in routine:
                        print(f"Routine {routine['routine_id']} learned from requests {routine['examples']}.",
                              file=sys.stderr)
                        for i, phrase in enumerate(routine["instructions"], 1):
                            if phrase:
                                print(f"Step {i} · {phrase}", file=sys.stderr)
                    else:
                        print(f"Routine · {routine['status']} · matching IDs {routine['choices']}", file=sys.stderr)
                for cue in result["order_evidence"]:
                    print(f"Sequence {cue['sequence_id']} suggests trying lesson {cue['first']} "
                          f"before {cue['second']} after {cue['outcome']}.", file=sys.stderr)
                for issue in result["unresolved"]:
                    print(f"Step {issue['index'] + 1} · {issue['status']} · matching lessons {issue['choices']}",
                          file=sys.stderr)
                for step in result["steps"]:
                    checks = step.get("checks", {})
                    print(f"Step {step['index'] + 1} · lesson {step['lesson_ids'][0]} · {len(checks.get('tested', []))} "
                          f"versions tested · {checks.get('status', 'refuted')}", file=sys.stderr)
                    for problem in step.get("questions", ()):
                        if result.get("joint") and checks.get("status") == "review_scope" and problem.get("candidates"):
                            if peers := problem.get("possible_results"):
                                existing = ", ".join(map(_edit_site, peers))
                                print(f"  The requested result may already be present at {existing}.", file=sys.stderr)
                            else:
                                print("  A local binding prevents testing every occurrence. "
                                      "Check the intended scope before choosing another.", file=sys.stderr)
                            for candidate in problem["candidates"]:
                                point = shlex.quote(_edit_site(candidate))
                                print(f"  Should this occurrence also change? To test it repeat the request "
                                      f"including --target-site {point}", file=sys.stderr)
                        if hint := _scope_hint(problem):
                            print(f"  In the temporary file at step {step['index'] + 1} · {hint}", file=sys.stderr)
                if joint := result.get("joint"):
                    print(f"Tested {len(joint['tested'])} combinations · {result['pattern']}", file=sys.stderr)
                    if question := joint.get("question"):
                        total = question["total"]
                        if question["sites"]:
                            print(f"Which locations must change? {total} combinations passed. "
                                  "Repeat the request with the required --target-site options.", file=sys.stderr)
                            for site in question["sites"]:
                                print(f"  --target-site {shlex.quote(_edit_site(site))} · in {site['support']} of {total}",
                                      file=sys.stderr)
                        else:
                            print(f"All {total} passing combinations use the same locations. "
                                  "Add a check that distinguishes the intended change.", file=sys.stderr)
                    if result["pattern"] == "target_mismatch":
                        print("No passing combination includes all requested locations.", file=sys.stderr)
                    if any("column" in item for item in joint["selected"]):
                        positions = ", ".join(map(_joint_line, joint["selected"]))
                        print(f"Selected locations (byte columns on shared lines) · {positions}", file=sys.stderr)
                    for site in joint.get("unchanged_outcomes", ()):
                        n = site["comparisons"]
                        print(f"Should step {site['step'] + 1} also change line {_joint_line(site)}? "
                              f"Test outcomes stayed the same in {n} comparison{'s' if n != 1 else ''}. "
                              "Add a check for that line with --test-edits.", file=sys.stderr)
                    for reason in joint.get("reasons", ()):
                        print(f"  Lines {_joint_lines(reason)} repaired {reason['check']}", file=sys.stderr)
                    if repeat := joint.get("repeat"):
                        print(f"Step {repeat['step'] + 1} applied twice. Each smaller change failed a check.",
                              file=sys.stderr)
                        if remaining := repeat.get("persisted"):
                            print("Both placements together cleared a check that every single and "
                                  f"cross-step pair missed · {', '.join(remaining)}", file=sys.stderr)
                        for trial in joint["tested"]:
                            if trial["after"] not in repeat["basis"]:
                                continue
                            print(f"  Lines {_joint_lines(trial)} · still failed {', '.join(trial['failed'])}",
                                  file=sys.stderr)
            if summary := result.get("comparison"):
                print(f"Confirmed checks · {len(summary['fixed'])} repaired · {summary['preserved']} preserved",
                      file=sys.stderr)
            for site in result.get("call_review", {}).get("sites", ()):
                print(f"No original test trace includes line {site['line']} in {site['caller']}(). "
                      f"What should this call to {site['target']}() return after the change?", file=sys.stderr)
            for site in result.get("call_review", {}).get("passing_only", ()):
                checks = ", ".join(site["checks"])
                print(f"Only tests that passed both versions reached line {site['line']} in {site['caller']}() "
                      f"on the original ({checks}). What result should the call to {site['target']}() give?",
                      file=sys.stderr)
            if finding := result.get("finding"):
                reasons = {
                    "repeated_site": "A run visits the same site more than once.",
                    "recovered": "An observed mismatch is followed by a match.",
                    "all_pass": "No observed reading differs from its expected value.",
                    "incompatible_runs": "The failing runs share no possible site.",
                    "protected_site": "A passing run also visits the suspected site.",
                    "need_reading": "The observations allow several sites.",
                    "located": "The observations identify one site.",
                }
                print(reasons[finding["status"]], *map(_edit_site, finding["sites"]), file=sys.stderr)
                if finding["status"] == "located" and not result["patch"]:
                    print("The lesson has no supported edit here.", file=sys.stderr)
            if result.get("method") == "dependent":
                if result.get("steps"):
                    for step in result["steps"]:
                        print(f"Checked {step['instruction']!r} on lines {step['changed']}.", file=sys.stderr)
                else:
                    reasons = {
                        "need_single_gap": "The first instruction must identify one missing value at one site.",
                        "unsupported_supply": "Use a suggested instruction and fill its missing words.",
                        "ambiguous_supply": "More than one lesson could supply this value.",
                        "supplier_mismatch": "The supplied edit did not identify the required declaration.",
                        "effect_mismatch": "The new scope or use does not match the original request.",
                    }
                    print(reasons.get(result["pattern"], "Review both instructions."), file=sys.stderr)
            if result["pattern"] == "need_distinct_instructions" and not result["questions"]:
                print("Teach the same lesson with another instruction and a different example. "
                      "You can also try --ask-edit with --lesson to review a possible example.", file=sys.stderr)
            if result.get("heredoc"):
                marker, language = result["heredoc"]
                print(f"Read the literal {marker} body as {language}. Locations refer to the script.", file=sys.stderr)
            if result["pattern"] == "unknown_instruction":
                print("No current lesson covers those words.", file=sys.stderr)
            if result["pattern"] == "ambiguous_instruction":
                if result.get("candidate_lessons"):
                    print("Choose a matching --lesson", *result["candidate_lessons"], file=sys.stderr)
                if result.get("candidate_routines"):
                    print("To select a sequence, use --ask-sequence with --test-edits and a matching --routine",
                          *result["candidate_routines"], file=sys.stderr)
            if result["pattern"] == "needs_sequence_checks":
                print("This instruction names a sequence. Supply trusted --test-edits for routine",
                      *result["candidate_routines"], file=sys.stderr)
            if result["pattern"] == "stale_sequence":
                print("Review the demonstrations again. Their evidence has changed for routine",
                      *result["candidate_routines"], file=sys.stderr)
            if row := result.get("correspondence"):
                print(f"Matched {row['pairs']} earlier pairs in the runs starting at lines "
                      f"{row['source']} and {row['target']}. Check the proposed insertion at line {row['insert']}.",
                      file=sys.stderr)
                if row["basis"] != "position":
                    why = {"both": "The neighbouring entries and ascending order agree.",
                           "ascending": "The new entries fit the existing ascending order.",
                           "neighbours": "The matched neighbours leave only one gap."}
                    print(f"Checked all {row['length']} destination rows. {why[row['basis']]}", file=sys.stderr)
                for field in row["omitted"]:
                    print(f"The proposed rows omit varying field {field['field']} "
                          f"with values {field['values']!r}. Check this omission.", file=sys.stderr)
            if result.get("method") == "rows" and (starts := result.get("destinations")):
                print("Several matching runs start at lines", *starts, file=sys.stderr)
            if result.get("output_basis") == "addition":
                print("Output fields are numbered within the insertion.", file=sys.stderr)
            for role in result.get("word_roles", []):
                details = []
                if role.get("parameter"):
                    details.append("names the new parameter used in the replacement expression")
                if role.get("forwarding"):
                    details.append("names the added parameter and the value passed to the call")
                if subject := role.get("subject"):
                    details.append(f"names the enclosing {subject}")
                for key, description in (("inputs", "matches input"), ("outputs", "supplies output")):
                    if positions := role[key]:
                        fields = "fields" if len(positions) > 1 else "field"
                        numbers = ", ".join(str(i + 1) for i in positions)
                        details.append(f"{description} {fields} {numbers}")
                print(f"Word {role['index'] + 1} {' and '.join(details)}.", file=sys.stderr)
            if result.get("kept_layout"):
                print("Keep the target's original spacing and separators.", file=sys.stderr)
            if shared := result.get("shared_units"):
                print("Propose only at sites shared by " + " and ".join(shared) + ".", file=sys.stderr)
            elif view := result.get("selection"):
                if view["status"] == "selected":
                    if view.get("within") and view.get("examples") == 1:
                        evidence = "One example can suggest a change. Recall it with --within for confirmation."
                    elif view.get("within"):
                        evidence = f"Found complete changes in {view['examples']} examples."
                    elif view.get("frame"):
                        evidence = f"An unchanged part of one field explains all {view['examples']} changes."
                    elif view.get("structures"):
                        evidence = f"Matched the varying fields in {view['examples']} examples."
                    elif "examples" in view:
                        evidence = f"A learned calculation explains all {view['examples']} changed fields."
                    elif "words" in view:
                        evidence = f"{view['words']} distinct words refer to observed fields or the enclosing name."
                        if view.get("copies"):
                            evidence += " A value in the change could come from the surrounding code."
                    else:
                        evidence = f"Nearest match differs in {view['nearest']} fields."
                    scope = "at one site" if view["size"] == 1 else f"among {view['size']} occurrences"
                    print(f"Selected {view['unit']} {scope}. {evidence}", file=sys.stderr)
                elif view["status"] == "ambiguous_unit":
                    if not view.get("contrast"):
                        print("Choose one of these units with --unit", *view["alternatives"], file=sys.stderr)
                else:
                    print("No comparable unit found. Supply --unit or show several examples.", file=sys.stderr)
            if result["pattern"] == "need_common_role":
                print("The replacement occupies different roles. Select examples of one role "
                      "with --teach-site or teach them separately.", file=sys.stderr)
            for span in result.get("taught_parts", []):
                print(f"Unit {_edit_site(span)} · taught lines {span['first']} to {span['last']}", file=sys.stderr)
            for span in result.get("windows", []):
                print(f"Unit {_edit_site(span)} · matched lines {span['first']} to {span['last']}", file=sys.stderr)
            for link in result.get("links", []):
                sites = " ".join(map(_edit_site, link["sites"]))
                print(f"Source {_edit_site(link['source'])} · {link['reason']} · {sites or 'no match'}",
                      file=sys.stderr)
            if args.follow_site and not args.teach_pair and not args.lesson:
                if result["lesson_ids"]:
                    print("Matching lessons", *result["lesson_ids"], file=sys.stderr)
                if result["pattern"] == "no_matching_lesson":
                    print("Check --unit or teach at least two related changes with --teach-pair.", file=sys.stderr)
                if result["pattern"] == "too_many_linked_lessons":
                    print("More than sixteen lessons match. Select one with --lesson.", file=sys.stderr)
            if removed := result.get("removed_occurrence"):
                print(f"Removes the nested {removed['unit']} at {_edit_site(removed)}. "
                      "Check whether it should still run.", file=sys.stderr)
            if result.get("other_sites"):
                print(f"Other working edits excluded from the lesson {result['other_sites']}", file=sys.stderr)
            if omitted := result.get("omitted_sites"):
                print("Left out of this preview", *map(_edit_site, omitted), file=sys.stderr)
            if scope := result.get("scope_options"):
                if scope.get("context"):
                    print("The examples used a different context. The reply affects only this preview.", file=sys.stderr)
                elif scope.get("rename"):
                    print("This changes a local declaration. Check for external callers and dynamic uses.",
                          file=sys.stderr)
                elif fixed := scope.get("fixed"):
                    pattern = " [one item] ".join(repr(text) for text in fixed)
                    print(f"Both items varied in the examples. The surrounding text stayed fixed.\n  {pattern}",
                          file=sys.stderr)
                    print("Check that the change makes sense at each site before choosing a group.", file=sys.stderr)
                else:
                    print("Review the proposed changes before choosing a group.", file=sys.stderr)
                for change in scope["changes"]:
                    print(f"  {_edit_site(change)}  {change['before']!r} -> {change['use']!r}", file=sys.stderr)
                for item in scope["groups"]:
                    print(f"  {item['choice']} ", *map(_edit_site, item["sites"]), file=sys.stderr)
                if args.save_session:
                    choice = scope["groups"][0]["choice"] if len(scope["groups"]) == 1 else "group-N"
                    print(f"Load the saved session with --answer-edit {result['request_id']} {choice} "
                          "for one preview.", file=sys.stderr)
                    if scope.get("can_omit"):
                        print("Use --omit-site with a listed location to leave it out of this preview.", file=sys.stderr)
                else:
                    print("Use --save-session to keep these choices.", file=sys.stderr)
            for question in result["questions"]:
                if "unit_scope" in question:
                    print(f"Should the same change apply at {_edit_site(question)}?", file=sys.stderr)
                    for choice, unit in question["unit_scope"].items():
                        print(f"  {choice} selects {unit}", file=sys.stderr)
                    if args.save_session:
                        print("Repeat this comparison with --load-session and "
                              f"--scope-answer {result['request_id']} yes or no.", file=sys.stderr)
                    else:
                        print("Repeat with --save-session to keep the question.", file=sys.stderr)
                    continue
                if "function" in question:
                    args_text = ", ".join(f"{key}={value}" for key, value in sorted(question["inputs"].items()))
                    print(f"What should {question['function']}({args_text}) return? The matching edits give",
                          *question["outputs"], file=sys.stderr)
                    print("Add the expected output to the function examples and repeat the request.", file=sys.stderr)
                    continue
                if "candidates" in question:
                    if result.get("scope_options"):
                        continue
                    choices = " ".join(map(_edit_site, question["candidates"]))
                    if question.get("overlap"):
                        print("The selected regions overlap. Use one --target-site at a time among", choices,
                              file=sys.stderr)
                        continue
                    if possible := question.get("possible_results"):
                        print("A possible result already appears at", *map(_edit_site, possible), file=sys.stderr)
                    if result["method"] == "computed":
                        print("The calculation needs a location. Check for earlier results and repeat "
                              f"--target-site for the intended positions among {choices}.", file=sys.stderr)
                        continue
                    if (result["method"] == "within" and
                            (result["pattern"] == "need_distinct_examples" or result.get("target_sites"))):
                        print(f"Select one body with --target-site from {choices} to review the proposed change.",
                              file=sys.stderr)
                        continue
                    insertion = {"linked": "the follow-up edit", "within": "the inner change",
                                 "instruction": "the requested change"}.get(result["method"], "the new statement")
                    print(f"Which sites need {insertion}? Repeat --target-site for "
                          f"the intended positions among {choices}.", file=sys.stderr)
                    continue
                point = _edit_site(question)
                if "run" in question:
                    print(f"Supply expected and actual values at {point} for {question['run']!r}, "
                          f"step {question['step']}.", file=sys.stderr)
                    continue
                if "options" in question:
                    if question.get("trial"):
                        if question.get("check_suite"):
                            if question.get("source_owner") != question.get("target_owner"):
                                print(f"The example came from {question['source_owner'] or 'an unnamed scope'}. "
                                      f"The match is in {question['target_owner'] or 'an unnamed scope'}.",
                                      file=sys.stderr)
                            print("Only the original file has been tested. "
                                  "Choosing use needs the same --test-edits and a passing change.", file=sys.stderr)
                        elif question.get("described"):
                            print("Check the suggested result for this instruction. "
                                  "Choosing use teaches the displayed change as the second example.", file=sys.stderr)
                        elif question.get("new_context"):
                            print("This occurrence has an unfamiliar context. Check whether it also belongs.",
                                  file=sys.stderr)
                        else:
                            print("One example so far. Choosing use teaches a second example.", file=sys.stderr)
                        if question.get("group"):
                            print(f"The same {question['group']} appears in different surroundings.", file=sys.stderr)
                        if question.get("moved"):
                            print("The same field appears in a different position. Check for unrelated uses.",
                                  file=sys.stderr)
                        sites = " ".join(map(_edit_site, question["covers"]))
                        print(f"Choosing use limits this preview to {sites}.", file=sys.stderr)
                    elif question.get("word"):
                        sites = " ".join(map(_edit_site, question["covers"]))
                        print("One example so far. Carry the name into the text or keep the text fixed?",
                              file=sys.stderr)
                        print(f"Choosing carry or fixed limits this preview to {sites}.", file=sys.stderr)
                    elif "carry" in question["options"]:
                        sites = " ".join(map(_edit_site, question["covers"]))
                        print(f"Review these sites before answering — {sites}", file=sys.stderr)
                        print("carry keeps the differing values at each site.", file=sys.stderr)
                        if "fixed" in question["options"]:
                            print("fixed copies those values from the examples.", file=sys.stderr)
                        print("A saved answer can affect other files. "
                              "Preview the answer without --save-session first.", file=sys.stderr)
                    elif result.get("method") == "rows":
                        print("Choosing use previews the insertion. Keep leaves this file as it is.", file=sys.stderr)
                    elif "use" in question["options"]:
                        roles = question.get("new_roles") or question["missing_roles"]
                        print(f"The context differs at {roles}.", file=sys.stderr)
                    count = len(question["covers"])
                    print(f"Which result at {point}? This could resolve {count} site{'s' if count != 1 else ''}.",
                          file=sys.stderr)
                    for label, body in question["options"].items():
                        print(f"  {label}  {body!r}", file=sys.stderr)
                    if args.save_session:
                        print(f"Load the saved session with --answer-edit {result['request_id']} CHOICE.",
                              file=sys.stderr)
                    else:
                        print("Use --save-session to keep this question.", file=sys.stderr)
                    continue
                if "like" in question:
                    given = _edit_site(question["like"])
                    print(f"Should {point} follow the edit at {given}? Show that edit and select the two "
                          f"working positions with --teach-site {given} --teach-site {point}.", file=sys.stderr)
                    continue
                if "computations" in question:
                    choices = ", ".join(f"{c['function']} gives {c['value']}" for c in question["computations"])
                    print(f"At {point}, {choices}. Show the intended value as another edit.", file=sys.stderr)
                    continue
                if "claims" in question:
                    claims = ", ".join(f"{c['lesson']} ({c['decision']})" for c in question["claims"])
                    print(f"Review {point} with lessons {claims}. Refine one lesson or select fewer.",
                          file=sys.stderr)
                    continue
                if missing := question.get("missing"):
                    subject = question.get("subject")
                    scope = f" in {subject[1]}" if subject else ""
                    print(f"At {point} the lesson needs {missing} as a local{scope}. "
                          "Where should it come from?", file=sys.stderr)
                    for suggestion in question["suggestions"]:
                        words = " ".join(w if w is not None else f"<word {i}>"
                                         for i, w in enumerate(suggestion["words"], 1))
                        print(f"Lesson {suggestion['lesson']} introduced a name in its examples. "
                              f"Consider {words!r}.", file=sys.stderr)
                    if question["suggestions"] and not result.get("files"):
                        print("To preview both edits, fill any open words and add --supply-edit with that "
                              "instruction.", file=sys.stderr)
                    continue
                if question.get("exception") == "name_in_use":
                    print(f"At {point} the declaration or local names differ, or a spelling is already in use.",
                          file=sys.stderr)
                    continue
                if hint := _scope_hint(question, review=result.get("scope_options", {}).get("context")):
                    print(hint, file=sys.stderr)
                    continue
                if "new_roles" in question:
                    new = [label for _, label in question["new_roles"]]
                    print(f"Line {point} has an unseen context {new}. "
                          f"Show an edit or mark it with --keep-line. "
                          f"This could resolve lines {question['covers']}.", file=sys.stderr)
                    continue
                values = json.dumps(question["alternatives"], ensure_ascii=False)
                print(f"Line {point} needs an example that distinguishes {values}.", file=sys.stderr)
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        elif result.get("scope_options") and not result["patch"]:
            print("Review the proposed change before previewing a patch.", file=sys.stderr)
        else:
            print(result["patch"] or "No additional changes proposed.", end="\n")
        return 0 if result["status"] in ("preview", "no_change") else 2
    if args.repeat_edit and not args.json:
        example = result["example"]
        print(f"Working edit at {example['path']}:{example['line']} since {example['commit']}. "
              "Showing only further changes.", file=sys.stderr)
    if search and not args.json:
        print(f"Commit {result['commit']} · {result['files']} sources · {sum(result['omitted'].values())} omitted",
              file=sys.stderr)
        if "test_commit" in result:
            print(f"Tests at {result['test_commit']} · {len(result['separated_tests'])} separated from sources",
                  file=sys.stderr)
        if args.repair:
            print(f"Public checks  {result['public_checks']}  ({result['trials']} candidate runs)", file=sys.stderr)
        for lead in result["leads"][:5]:
            line = f":{lead['line']}" if lead["line"] else ""
            print(f"  {lead['path']}{line}  {', '.join(lead['terms'])}", file=sys.stderr)
    if args.explain:
        explain(result.get("native_graph", {}))
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif result["status"] == "needs_clarification":
        print(result["reason"], file=sys.stderr)
        for node in result.get("native_graph", {}).get("nodes", []):
            if node["type"] == "BlockChoice":
                choice = node["attrs"]
                print(f"  Line {choice['line']}  {choice['instruction']}", file=sys.stderr)
    else:
        print(result.get("patch") or result.get("diff_view") or "Already satisfied.", end="\n")
        if args.prepare:
            print(f"--base-sha256 {result['base_sha256']} --review {result['review']}")
        if args.apply:
            print(f"Backup saved at {result['backup']}")
    return 2 if result["status"] == "needs_clarification" else 0


if __name__ == "__main__":
    raise SystemExit(main())
