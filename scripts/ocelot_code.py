"""Preview a native Ocelot code change. Single-file writes use Ozagia's reviewed dispatcher."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if __name__ == "__main__" and not __package__:
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root), str(root / "runners/dsl/python")]

from domains.repository_coding import discover, line_example, plan_text, propose, repair
from domains.repository_snapshot import EDITOR_SUFFIXES, MAX_BYTES, check_creations, read_commit


def source_path(root: Path, name: str) -> Path:
    """Only ordinary files named relative to the requested workspace."""
    if (not name or Path(name).is_absolute() or name != Path(name).as_posix()
            or any(part.lower() in ("..", ".", ".git", ".ozagia") for part in name.split("/"))
            or (Path(name).suffix not in EDITOR_SUFFIXES and Path(name).name != "requirements.txt")):
        raise ValueError(f"expected a relative source path, got {name!r}")
    path = root / name
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_size > MAX_BYTES):
        raise ValueError(f"expected a regular, unlinked source of at most 4 MiB at {name!r}")
    return path


def _read_sources(root: Path, files: list[str]) -> dict[str, str]:
    """Read only the named files. Preserve byte-order marks and line endings."""
    if not 1 <= len(files) <= 16 or len(set(files)) != len(files):
        raise ValueError("provide between 1 and 16 distinct files")
    sources = {}
    remaining = MAX_BYTES
    for name in files:
        with source_path(root.resolve(), name).open("rb") as stream:
            raw = stream.read(remaining + 1)
        remaining -= len(raw)
        if remaining < 0:
            raise ValueError("source snapshots exceed 4 MiB")
        sources[name] = raw.decode("utf-8")
    return sources


def preview(root: Path, files: list[str], instructions: str) -> dict:
    return check_creations(root, propose(instructions, _read_sources(root, files)))


def edit(root, script, *, write=False):
    """Ozagia adapter callback. Only the dispatcher may authorize a write."""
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
            order = {"failures_first": True} if args.repair_failures_first else {}
            with observe(inventory, files, python_root=args.python_root or ".", records=args.repair_records,
                         conditions=args.repair_conditions, routes=args.repair_routes,
                         assertions=args.repair_assertions, **order) as checks:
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
    check_creations(args.root, answer, commit=commit)
    with _suite_inputs(args, sources, args.verify_suite or args.verify_pytest) as (inventory, files, pins):
        result = verify_proposal(agent, args.record_checks, answer, inventory, args.verify_test or (),
                                 examples=_load_examples(args.verify_examples) if args.verify_examples else None,
                                 test_files=args.verify_test_file, suite_files=files if args.verify_suite else (),
                                 pytest_files=files if args.verify_pytest else (), python_root=args.python_root or ".")
        return {**result, "commit": commit, **pins}


def _repeat_edit(args, scope):
    """Bind the preview to the same working bytes that supplied the example."""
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
        if args.proposal_json is not None:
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
        check_creations(args.root, result, commit=result.get("commit"))
        if args.save_session:
            _publish_session(agent, args.save_session, args.root)
        return result


def _explain_repair(nodes, edges, goal):
    candidates = edges[goal, "considers"]
    noun = "candidate" if len(candidates) == 1 else "candidates"
    print(f"  {len(candidates)} repair {noun}", file=sys.stderr)
    for question in edges[goal, "needs_comparison"]:
        print(f"    {nodes[question]['attrs']['request']}", file=sys.stderr)
        for option in edges[question, "compares_repair"]:
            site = nodes[option]["attrs"]
            print(f"      {site['operation'].replace('_', ' ')} at {site['path']}:{site['line']}", file=sys.stderr)
    for owner in [goal, *candidates]:
        for observation in edges[owner, "measured_by"]:
            for reason in edges[observation, "rejects_option"]:
                option = nodes[reason]["attrs"]["option"]
                for caller in edges[reason, "rejected_at"]:
                    name = nodes[caller]["attrs"]["name"]
                    count = len(edges[caller, "reported_by"])
                    print(f"    {name} rejected {option} in {count} failing "
                          f"{'check' if count == 1 else 'checks'}.", file=sys.stderr)
    for receipt in edges[goal, "measured_by"]:
        facts = nodes[receipt]["attrs"]
        print(f"    Parent had {facts['passed']} passing and {facts['failed']} failing checks", file=sys.stderr)
        for check in edges[receipt, "reproduces"]:
            print(f"      Failed  {nodes[check]['attrs']['name']}", file=sys.stderr)
        for site in edges[receipt, "rejects_keyword"]:
            location = nodes[site]["attrs"]
            count = len(edges[site, "reported_by"])
            print(f"    Matched a rejected argument to {location['path']} line {location['line']} "
                  f"from {count} failing {'check' if count == 1 else 'checks'}.", file=sys.stderr)
    for receipt in edges[goal, "order_trial"]:
        facts = nodes[receipt]["attrs"]
        print(f"    Failures first  {facts['status']}, {facts['additional_lines']} additional "
              "source lines reached by failing checks.", file=sys.stderr)
        if int(facts.get("relocated_messages", 0)):
            print("      Only object addresses changed in "
                  f"{facts['relocated_messages']} pytest failure explanation(s).", file=sys.stderr)
    for receipt in edges[goal, "condition_trial"]:
        facts = nodes[receipt]["attrs"]
        if nodes[receipt]["type"] == "CodeConditionSample":
            print(f"    Observed {facts['visits']} visits at {facts['sites']} branch sites.", file=sys.stderr)
        else:
            direction = "skip" if facts["original"] == "true" else "take"
            print(f"    Diagnostic only. Always {direction} the branch in {facts['path']}:{facts['line']}. "
                  f"Fixed {facts['fixed']}, lost {facts['regressed']}, result {facts['status']}.", file=sys.stderr)
    for owner in candidates:
        for proof in edges[owner, "derives_schedule"]:
            facts = nodes[proof]["attrs"]
            for site in edges[proof, "imports_at"]:
                location = nodes[site]["attrs"]
                print(f"    {location['failing_checks']} failed imports identify {facts['ready']} and "
                      f"{facts['rank']}. Insert before {location['before']} in {location['path']}.", file=sys.stderr)
        for proof in edges[owner, "derives_preparation"]:
            facts = nodes[proof]["attrs"]
            print(f"    {facts['example']} line {facts['line']} calls {facts['owner']}.{facts['method']}. "
                  f"Check {facts['gate']} and plan from {facts['collection']}.", file=sys.stderr)
        for proof in edges[owner, "derives_decision"]:
            facts = nodes[proof]["attrs"]
            print(f"    {facts['example']} line {facts['line']} calls {facts['owner']}.{facts['method']} "
                  f"with {facts['input']}. Use {facts['reader']} and recheck {facts['watch']}.", file=sys.stderr)
        for proof in edges[owner, "follows_assertions"]:
            facts = nodes[proof]["attrs"]
            print(f"    For {facts['owner']}.{facts['member']}, {facts['rule']}.", file=sys.stderr)
            for example in edges[proof, "supported_by_assertion"]:
                event = nodes[example]["attrs"]
                original = "passing" if event["passed"] == "true" else "failing"
                print(f"      {event['path']} line {event['line']} expects {event['relation']}. "
                      f"The {original} test reached production line {event['production_line']}.", file=sys.stderr)
            for trial in edges[owner, "measured_by"]:
                for entry in edges[trial, "executes_method"]:
                    line = nodes[entry]["attrs"]["line"]
                    print(f"      The repaired tests reached the method on line {line} "
                          "and every listed assertion.", file=sys.stderr)
        for proof in edges[owner, "uses_decorator_contract"]:
            facts = nodes[proof]["attrs"]
            print(f"    Pass self to {facts['callback']} in @{facts['factory']}. "
                  f"{facts['adapter']} keeps the original arguments for {facts['default']} "
                  f"from {facts['path']} line {facts['line']}.", file=sys.stderr)
            for site in edges[proof, "needs_site"]:
                evidence = nodes[site]["attrs"]
                print(f"      Line {evidence['line']}  {evidence['member']} {evidence['role']}", file=sys.stderr)
        for proof in edges[owner, "uses_class_contract"]:
            facts = nodes[proof]["attrs"]
            print(f"    In {facts['class']}, use {facts['target']} for {facts['subject']}.", file=sys.stderr)
            for site in edges[proof, "needs_site"]:
                evidence = nodes[site]["attrs"]
                reached = " in every failing check" if evidence["every_failure"] == "true" else ""
                print(f"      Line {evidence['line']}  {evidence['member']} {evidence['role']}{reached}",
                      file=sys.stderr)
        for proof in edges[owner, "dispatches_through"]:
            facts = nodes[proof]["attrs"]
            lock = f" Reentrant lock {facts['lock']}." if facts["lock"] else ""
            print(f"    Route {facts['owner']}.{facts['batch']} through {facts['member']}. "
                  f"{facts['child']} calls {facts['hook']} in {facts['path']} on line {facts['effect']}.{lock}",
                  file=sys.stderr)
        for proof in edges[owner, "extends_api"] + edges[owner, "renames_method"] + edges[owner, "uses_callback_default"]:
            facts = nodes[proof]["attrs"]
            if "default" in facts:
                print(f"    Use {facts['default']} when {facts['member']} is None in {facts['owner']}.",
                      file=sys.stderr)
            elif "old" in facts:
                print(f"    Rename {facts['owner']}.{facts['old']} to {facts['member']}. "
                      f"{facts['receiver']} reported the missing method.", file=sys.stderr)
                for node in edges[proof, "inherited_by"]:
                    child = nodes[node]["attrs"]
                    print(f"      {child['class']} inherits the method in {child['path']} on line {child['line']}.",
                          file=sys.stderr)
            else:
                print(f"    Add {facts['member']} to {facts['owner']}.", file=sys.stderr)
            for site in edges[proof, "needs_site"]:
                anchor = nodes[site]["attrs"]
                print(f"      Line {anchor['line']}  {anchor['role']}", file=sys.stderr)
        for proof in edges[owner, "refines_condition"]:
            print(f"    Test whether {nodes[proof]['attrs']['predicate']} separates the observed cases.",
                  file=sys.stderr)
        for proof in edges[owner, "reads_collection"]:
            facts = nodes[proof]["attrs"]
            uses = ", ".join(nodes[n]["attrs"]["line"] for n in edges[proof, "iterated_by"])
            print(f"    Try {facts['call']} on lines {uses}. "
                  f"{facts['class']} declares the method in {facts['path']}:{facts['line']} "
                  f"and iterates its result on line {facts['example']}.", file=sys.stderr)
        for proof in edges[owner, "reports_extremum"]:
            facts = nodes[proof]["attrs"]
            print(f"    {facts['example']} line {facts['line']} pairs {facts['value']} "
                  f"and {facts['position']} on {facts['record']}.", file=sys.stderr)
            print(f"      {facts['factory']} compares {facts['seed']} and {facts['measure']} "
                  f"with {facts['limit']} before returning on line {facts['returned']}.", file=sys.stderr)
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
            elif facts["rule"] == "save_before_write":
                print(f"    Save the old value of {facts['value']} under the same key before writing.", file=sys.stderr)
            elif facts["rule"] == "consume_forwarded_option":
                print(f"    Consume {facts['value']} once and evaluate the default only when absent.", file=sys.stderr)
            elif facts["rule"] == "missing_record_attribute":
                print(f"    Try the earlier field {facts['value']}.", file=sys.stderr)
            support = edges[proof, "supported_by"]
            if support:
                print(f"    {facts['rule'].replace('_', ' ')} for {facts['value']} in {facts['path']}",
                      file=sys.stderr)
                for point in support:
                    source = nodes[point]["attrs"]
                    print(f"      Line {source['line']}  {source['role']}", file=sys.stderr)
            for where in edges[proof, "updates_related_method"]:
                data = nodes[where]["attrs"]
                print(f"      Update the related method in {data['path']} at byte {data['start_byte']} "
                      f"with {data['replacement']!r}.", file=sys.stderr)
            for where in edges[proof, "extends_import"]:
                data = nodes[where]["attrs"]
                print(f"      Extend the import in {data['path']} at byte {data['start_byte']} "
                      f"with {data['replacement']!r}.", file=sys.stderr)
            for where in edges[proof, "removes_unused_import"]:
                data = nodes[where]["attrs"]
                print(f"      Remove the unused import in {data['path']} at byte {data['start_byte']}.",
                      file=sys.stderr)
            for helper in (edges[proof, "uses_iterator"] + edges[proof, "raises_exception"]
                           + edges[proof, "uses_decorator"] + edges[proof, "exported_by"]):
                data = nodes[helper]["attrs"]
                print(f"      Reuse {data['symbol']} from {data['path']}:{data['line']}", file=sys.stderr)
                for point in edges[helper, "supported_by"]:
                    source = nodes[point]["attrs"]
                    print(f"        Line {source['line']}  {source['role']}", file=sys.stderr)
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
        if change["operation"] == "route_keyword":
            if evidence["phase"] == "candidate":
                print(f"      {change['replacement']}", file=sys.stderr)
        elif change["operation"] == "combine_repairs":
            for component in edges[owners[receipt], "combines"]:
                part = nodes[component]["attrs"]
                print(f"      Line {part['line']}  {part['operation']}  {part['replacement']!r}", file=sys.stderr)
        elif (evidence["phase"] == "candidate" and evidence["status"] == "improved"
                and change["operation"] not in {"linked_record_fields", "summarize_record",
                                                "exception_policy", "return_field", "accept_keyword"}):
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
    for question in edges[current, "asks_constructor_policy"]:
        facts = nodes[question]["attrs"]
        print(f"  {facts['owner']} in {facts['path']} accepts a dictionary. "
              "Check which value should win when a positional and keyword entry share a key.", file=sys.stderr)
        for order in ("first", "last"):
            print(f"    --detail {facts[order]!r}", file=sys.stderr)
    for target in edges[current, "requests_declaration"]:
        fact = nodes[target]["attrs"]
        print(f"  Requested change to {fact['name']} in {fact['path']} on line {fact['line']}.",
              file=sys.stderr)
    for conflict in edges[current, "needs_control_for"]:
        fact = nodes[conflict]["attrs"]
        print(f"  A passing edit conflicts with {fact['subject']} on line {fact['witness']}  "
              f"{fact['reason'].replace('_', ' ')}", file=sys.stderr)
    for policy in edges[current, "limits_length"]:
        facts = nodes[policy]["attrs"]
        print(f"  Forward {facts['option']} on {facts['acquire']} and clear it on {facts['release']}.",
              file=sys.stderr)
    for policy in edges[current, "compares_limits"]:
        for consumer in edges[policy, "browser_limits"] + edges[policy, "native_limits"]:
            rule = nodes[consumer]["attrs"]
            print(f"  {rule['function']} on line {rule['line']} accepts up to {rule['count']} rows "
                  f"with distinct values and labels up to {rule['width']} characters.", file=sys.stderr)
    for policy in edges[current, "offers_rows"]:
        facts = nodes[policy]["attrs"]
        print(f"  Offer up to {facts['count']} {facts['option']} from {facts['producer']} through "
              f"{facts['caller']} to {facts['output']} for {facts['audience']} views.", file=sys.stderr)
        print(f"    Check {facts['owner']}.{facts['current']} before and after reading. "
              f"Match {facts['term']} and {facts['actor']}.{facts['endpoint']}.", file=sys.stderr)
    for policy in edges[current, "tracks_changes"]:
        facts = nodes[policy]["attrs"]
        print(f"  Keep the last {facts['limit']} completed changes to {facts['class']}.{facts['field']}. "
              f"Read {facts['member']}.{facts['reader']} for one {facts['owner']} at a time. "
              f"Use the examples in {facts['examples']}.", file=sys.stderr)
        if facts["serialize"] == "true":
            print("  Hold the existing lock across completion. Check that callbacks never reacquire it.",
                  file=sys.stderr)
        if facts["retain_on_repeat"] == "true":
            print("  A repeated selection keeps the previous owner.", file=sys.stderr)
        if facts["printable"] == "true":
            print(f"  Require printable owner and item IDs up to {facts['width']} characters.", file=sys.stderr)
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
            for binding in edges[revision, "public_binding"]:
                item, = edges[binding, "reexports_item"]
                source, route = nodes[item]["attrs"], nodes[binding]["attrs"]
                verb = "Keep" if route["present"] == "true" else "Add"
                origin = "Re-exported" if edges[item, "forwarded_by"] else "Declared"
                print(f"     {verb} {route['module']}::{route['name']} at line {route['line']}. "
                      f"{origin} in {source['path']} on line {source['line']}.", file=sys.stderr)
                if source.get("scope", "true") != "true":
                    print(f"       Available under cfg({source['scope']}).", file=sys.stderr)
                for variant in edges[item, "defined_when"]:
                    facts = nodes[variant]["attrs"]
                    if facts["condition"] != "true":
                        print(f"       Definition on line {facts['line']} under cfg({facts['condition']}).",
                              file=sys.stderr)
            for observation in edges[revision, "observed"]:
                if nodes[observation]["type"] == "CodeVisitLifecycle":
                    rule = nodes[observation]["attrs"]
                    print(f"     Record after {rule['effects']} effects of {rule['writer']}. "
                          f"Remove stale visits during {rule['removal']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeFileUse":
                    rule = nodes[observation]["attrs"]
                    print(f"     {rule['method']} line {rule['line']}  {rule['effect']}  {rule['bound']}",
                          file=sys.stderr)
                elif nodes[observation]["type"] == "CodeSchedulingPolicy":
                    rule = nodes[observation]["attrs"]
                    print(f"     Validate {rule['width']}-digit revisions and the full dependency graph. "
                          f"Rank by {rule['ordering']} before limiting to {rule['capacity']}.", file=sys.stderr)
                    print(f"     Eligible rows require {rule['eligibility']}.", file=sys.stderr)
                    if rule.get("handling"):
                        print(f"     {rule['handling']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeReviewedSelection":
                    rule = nodes[observation]["attrs"]
                    print(f"     Require {rule['gate']}.{rule['field']} = {rule['state']}. "
                          f"Select from {rule['collection']} using {rule['selector']} before "
                          f"restricting {rule['pins']}.", file=sys.stderr)
                    print(f"     Compare {rule['planner']} and {rule['preview']} via {rule['validator']}.",
                          file=sys.stderr)
                elif nodes[observation]["type"] == "CodeDecisionTable":
                    rule = nodes[observation]["attrs"]
                    print(f"     Read {rule['reader']}.{rule['field']}, default to {rule['otherwise']}.",
                          file=sys.stderr)
                    for case in edges[observation, "handles_state"]:
                        item = nodes[case]["attrs"]
                        print(f"       When {item['state']}", file=sys.stderr)
                        for test in edges[case, "considers_case"]:
                            fact = nodes[test]["attrs"]
                            print(f"         {fact['condition']}  →  {fact['label']}", file=sys.stderr)
                        print(f"         Otherwise  {item['fallback']}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeStateGuard":
                    rule = nodes[observation]["attrs"]
                    print(f"     Recheck {rule['paused']} and {rule['key']} from {rule['snapshot']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeBoundedRead":
                    rule = nodes[observation]["attrs"]
                    print(f"     Follow {rule['method']} in {rule['example']} line {rule['line']}. "
                          f"Check {rule['identity']}, {rule['version']} and {rule['partial']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeExtremum":
                    rule = nodes[observation]["attrs"]
                    print(f"     Start with {rule['seed']}. On line {rule['line']} track {rule['counter']} when "
                          f"{rule['measure']} {rule['comparison']} {rule['value']}.", file=sys.stderr)
                elif nodes[observation]["type"] == "CodeOptionUse":
                    rule = nodes[observation]["attrs"]
                    print(f"     {rule['function']} line {rule['line']}  {rule['action']} "
                          f"{rule['option']}  {rule['target']}", file=sys.stderr)
                elif nodes[observation]["type"] == "CodePriorValidation":
                    rule = nodes[observation]["attrs"]
                    print(f"     Keep {rule['name']} validation on line {rule['line']} ahead of the new check",
                          file=sys.stderr)
                elif nodes[observation]["type"] == "GuardRule":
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
                elif nodes[observation]["type"] == "CodeTileRegions":
                    rule = nodes[observation]["attrs"]
                    print(f"     Collect up to {rule['capacity']} rectangles in "
                          f"{rule['type']}.{rule['method']} when {rule['changed']} is true. "
                          f"Use {rule['bounds']} if capacity is exceeded.", file=sys.stderr)
                    if rule.get("unit"):
                        print(f"     Measure changed {rule['unit']} and {rule['on_error']} regions on error.",
                              file=sys.stderr)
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
    parser.add_argument("--file", dest="files", action="append")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--repeat-edit", action="store_true",
                        help="preview further edits from one working line changed since --revision (default HEAD)")
    action.add_argument("--ticket", help="search eligible committed sources and preview a change")
    action.add_argument("--clarify", type=int, metavar="ID", help="answer a previous search on the same corpus")
    action.add_argument("--replay", type=int, metavar="ID", help="rebind a saved plan to named files")
    action.add_argument("--record-checks", type=int, metavar="ID", help="compare reported checks for a proposal")
    parser.add_argument("--observations", type=Path, help="JSON parent and candidate results for --record-checks")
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
    parser.add_argument("--revision", help="HEAD or a commit ID for searches or --repeat-edit (default HEAD)")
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
    parser.add_argument("--repair-conditions", action="store_true",
                        help="sample primitive categories at selected branches and test alternate outcomes")
    parser.add_argument("--repair-failures-first", action="store_true",
                        help="repeat pytest with failures first, then require a passing repair in both orders")
    parser.add_argument("--repair-routes", action="store_true",
                        help="follow rejected Python keyword arguments to an existing checked option across modules")
    parser.add_argument("--repair-records", action="store_true",
                        help="let the editor read supplied tests to match rejected fields or derive record properties")
    parser.add_argument("--repair-assertions", action="store_true",
                        help="allow ordinary repair to also read the supplied tests for protocol assertions")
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
    parser.add_argument("--trial-budget", type=int, help="maximum trials including diagnosis and confirmation (2–256)")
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
    if args.repair_assertions and (not (args.repair_suite or args.repair_pytest) or args.repair_records
                                  or args.repair_conditions or args.repair_routes or args.repair_failures_first
                                  or args.repair_from is not None):
        parser.error("--repair-assertions needs a separate --repair-suite or --repair-pytest run")
    if args.repair_failures_first and (not args.repair_pytest or args.repair_routes or args.repair_conditions
                                      or args.repair_records or args.repair_from is not None
                                      or (args.trial_budget is not None and args.trial_budget < 3)):
        parser.error("--repair-failures-first needs --repair-pytest, at least three trials and no other repair mode")
    if args.repair_routes and (not (args.repair_suite or args.repair_pytest)
                               or args.repair_records or args.repair_conditions or args.repair_from is not None):
        parser.error("--repair-routes needs --repair-suite or --repair-pytest without conditions, records or transfer")
    if args.repair_conditions and (not (args.repair_suite or args.repair_pytest)
                                   or args.repair_records or args.repair_from is not None):
        parser.error("--repair-conditions needs --repair-suite or --repair-pytest without records or transfer")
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
    if args.trial_budget is not None and (not checks or not 2 <= args.trial_budget <= 256):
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
    if args.revision is not None and not (search or args.repeat_edit):
        parser.error("--revision needs --ticket, --clarify or --repeat-edit")
    if args.verify_test_file and not args.verify_test:
        parser.error("--verify-test-file needs at least one --verify-test")
    if args.python_root is not None and (not args.python_root or not (args.proposal_json or checks)):
        parser.error("--python-root needs repair checks or a reviewed --proposal-json")
    if args.proposal_json is not None:
        if args.record_checks is None or not verify_checks or args.observations is not None:
            parser.error("--proposal-json needs --record-checks and one form of local verification")
    elif verify_checks:
        parser.error("local verification needs --proposal-json")
    elif (args.observations is not None) != (args.record_checks is not None):
        parser.error("use --record-checks with --observations or a reviewed --proposal-json")
    if args.record_checks is not None:
        if (args.files and args.proposal_json is None) or guided or args.lesson or args.explain or not args.save_session:
            parser.error("record observations with --save-session and no edit options")
    elif args.replay is not None:
        if not args.files or guided or args.lesson:
            parser.error("supply --file for replay, without new instructions or lessons")
    elif not args.repeat_edit and args.ticket is None and not args.repair and (not guided or (not args.files and not search)):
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
            with args.plan.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError("JSON plan exceeds 64 KiB")
            instructions = plan_text(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object))
        if args.repeat_edit:
            result = _repeat_edit(args, instructions)
        elif session:
            result = _session_preview(args, instructions)
        elif args.ticket is not None:
            commit, sources, omitted = read_commit(args.root, args.revision or "HEAD", args.files, include_html=True)
            result = _repair(args, sources) if args.repair else discover(args.ticket, sources, instructions=instructions)
            result.update(commit=commit, omitted=omitted)
            check_creations(args.root, result, commit=commit)
        elif args.prepare or args.apply:
            result = reviewed_edit(args.root.resolve(), args.files[0], instructions,
                                   base_sha256=args.base_sha256, review=args.review,
                                   apply=args.apply)
        else:
            result = preview(args.root, args.files, instructions)
    except ImportError as exc:
        if session:
            parser.error(f"the agent session needs the native substrate ({exc})")
        parser.error(f"install Ozagia for --prepare and --apply ({exc})")
    except (OSError, ValueError, TimeoutError) as exc:
        parser.error(str(exc))
    if args.record_checks is not None:
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] in ("improved", "preservation_only") else 2
    if args.save_session and not args.json:
        print(f"Request {result['request_id']} · lessons {result['lesson_ids']}", file=sys.stderr)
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
