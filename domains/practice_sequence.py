"""Observe and render the file versions requested by the sequence rules."""
import difflib
import hashlib
from pathlib import Path

from substrate_rs import NodeID

from domains import binding_transfer, code_practice, practice_checks, practice_joint, practice_routines
from substrate.boot_core import ensure_native_seeds


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _steps(world, steps):
    if not isinstance(steps, list) or not 2 <= len(steps) <= 8:
        raise ValueError("supply a list of two to eight ordered lessons")
    for step in steps:
        if isinstance(step, str):
            yield dict(lesson=None, instruction=binding_transfer.instruction_words(step))
            continue
        if not isinstance(step, dict) or set(step) not in ({"lesson_id"}, {"lesson_id", "instruction"}):
            raise ValueError("supply a taught phrase or a lesson_id and optional instruction per step")
        lesson = code_practice._lesson(world, step["lesson_id"])
        instruction = binding_transfer.instruction_words(step["instruction"]) if "instruction" in step else None
        if binding_transfer._instructed(world, lesson) != bool(instruction):
            raise ValueError("give an instruction for each described lesson only")
        yield dict(lesson=lesson, instruction=instruction)


def _lines(original, revised):
    rows = difflib.SequenceMatcher(None, original.splitlines(True), revised.splitlines(True))
    return [i + 1 for kind, start, end, _, _ in rows.get_opcodes() if kind != "equal"
            for i in range(start, max(end, start + 1))]


def preview(world, path, working, steps, checker, *, reorder=False, together=False, query=None, heredoc=None,
            target_sites=()):
    if not isinstance(path, str) or not isinstance(working, str) or not callable(checker):
        raise ValueError("use one file and a trusted checker")
    return preview_files(world, {path: working}, steps, checker, reorder=reorder, together=together,
                         query=query, heredoc=heredoc, target_sites=target_sites)


def preview_files(world, sources, steps, checker, *, reorder=False, together=False, query=None, heredoc=None,
                  target_sites=()):
    if type(reorder) is not bool:
        raise ValueError("reorder must be a boolean")
    code_practice.source_files(sources, None, 16)
    if not callable(checker):
        raise ValueError("supply a trusted checker for the complete set of files")
    working = sources.copy()
    multi = len(working) > 1
    path = None if multi else next(iter(working))
    if query is not None and (steps is not None or reorder or together):
        raise ValueError("a learned sequence supplies its own steps and mode")
    script = list(_steps(world, steps)) if query is None else []
    if type(together) is not bool or (together and (reorder or len(script) != 2)):
        raise ValueError("joint checks need exactly two lessons without reordering")
    sites = practice_joint.required_sites(target_sites, working)
    if sites and query is None and not together:
        raise ValueError("only joint checks accept required target sites")
    languages = {code_practice.LANGUAGE[Path(name).suffix] for name in working}
    if len(languages) != 1:
        raise ValueError("a sequence needs a common source language")
    views = [(languages.pop(), None)]

    def validate(text):
        if heredoc is not None:
            _, body, _, _ = code_practice._literal_body(text, heredoc[0], "script")
            code_practice._tree(body, heredoc[1], "literal body")

    if heredoc is not None:
        heredoc = code_practice._body_spec(list(working), heredoc)
        views.append((heredoc[1], heredoc))
        for text in working.values():
            validate(text)
    ensure_native_seeds(world.s, world.agent, (binding_transfer.SEED,))
    series = binding_transfer._add(world, world.agent, "checks_sequence", "BindingSequence",
                                   path=path, before=practice_joint.snapshot(working), inputs=script, history=[], pending=True,
                                   reorder=reorder, together=together, query=query, views=views, required_sites=sites)

    def receive():
        world.s.tick(max_steps=1024)
        attrs = world.s.node(series)["attrs"]
        if attrs["pending"] or not attrs.get("command"):
            raise ValueError("the graph did not finish checking the edit sequence")
        return attrs["command"]

    current, observed = working, []
    command = receive()
    state = world.s.node(series)["attrs"]
    if sites and command["op"] == "measure" and state.get("received_sites") != sites:
        raise ValueError("the saved session did not acknowledge the required target sites")
    together = state["together"]

    def check_pair(*args):
        if heredoc is not None:
            for text in (args[0].values() if multi else [args[1]]):
                validate(text)
        return checker(*args)

    versions = practice_joint.FileVersions(working, check_pair) if together else None
    check = {"check_files" if multi else "checker": versions if together else checker}
    # Allow two batches of combined versions and one confirmation.
    size = len(state["inputs"])
    limit = size * (size + 1) // 2 if reorder else size
    for _ in range(limit + 1 + 2 * int(together)):
        if command["op"] == "measure":
            spec = command["step"]
            view = spec.get("view")
            # An older session can only request the original single view.
            if (view is not None or heredoc is not None) and view not in views:
                raise ValueError("the saved session did not select a supplied source view")
            words = spec.get("instruction")
            staged = {}
            result = code_practice.preview_files(
                world, current, lesson_id=spec["lesson"].value,
                instruction=" ".join(w for _, w in words) if words else None, within=spec.get("within", False),
                **check, _sequence=series, _staged=staged,
                heredoc=view[1] if view else None, _container=heredoc)
            current = staged
            observed.append({k: v for k, v in result.items() if k in {
                "request_id", "lesson_ids", "instruction", "before", "after", "files", "changed", "changed_sites",
                "checks", "refutations", "questions", "windows"}})
            if heredoc is not None:
                observed[-1]["view"] = view
            observed[-1]["index"] = spec["index"]
            world.s.set_attr(series, "reply", dict(request=NodeID(result["request_id"]),
                                                   after=practice_joint.snapshot(current)))
        elif command["op"] in ("combine", "extend"):
            readings = [versions.measure(pair) for pair in command["pairs"]]
            key = "joint_readings" if command["op"] == "combine" else "additional_readings"
            world.s.set_attr(series, key, readings)
        elif command["op"] == "confirm":
            if together:
                current = versions.render(command["pair"])
            world.s.set_attr(series, "confirmation", practice_checks.read_snapshot(checker, current))
        else:
            break
        world.s.set_attr(series, "pending", True)
        command = receive()

    state = command["op"]
    if state in ("measure", "combine", "extend", "confirm"):
        raise ValueError("too many file requests for the supplied steps")
    def versions_of(files):
        return [dict(path=name, before=_digest(text), after=_digest(files[name])) for name, text in working.items()]

    patch, rejected = "", []
    if state == "preview":
        confirmed = list(command["after"]) if multi else command["after"]
        if confirmed != practice_joint.snapshot(current):
            raise ValueError("the final file differs from the confirmed preview")
        patch = "".join(code_practice._patch(name, text, current[name]) for name, text in working.items())
        receipt = binding_transfer.rendered(world, series, versions_of(current), _digest(patch))
        rejected = binding_transfer.refutations(receipt)
        if receipt["outcome"] != "preview":
            state, patch = "refuted", ""
    final = current if patch else working
    details = practice_checks.callers(world, series, checker, path, current[path]) if patch and not multi else {}
    if multi:
        details["files"] = versions_of(final)
        changed = [f"{name}:{i}" for name, text in working.items() for i in _lines(text, final[name])]
    else:
        details.update(versions_of(final)[0])
        changed = _lines(working[path], final[path])
    status = {"preview": "preview", "already_satisfied": "no_change"}.get(state, "needs_clarification")
    attrs = world.s.node(series)["attrs"]
    if together:
        details["joint"] = practice_joint.describe(attrs, command if patch else {})
    if query is not None:
        details["routine"] = practice_routines.describe(attrs)
    assigned = attrs["steps"]
    evidence = [dict(sequence_id=cue["sequence"].value, first=cue["first"].value, second=cue["second"].value,
                     outcome=cue["outcome"], attempt=cue["attempt"])
                for cue in attrs.get("preferences") or ()]
    missing = [dict(index=s["index"], status=s["status"], choices=sorted(n.value for n in s["choices"]))
               for s in assigned if s["lesson"] is None]
    return dict(request_id=series.value, lesson_ids=[s["lesson"].value for s in assigned if s["lesson"] is not None],
                status=status, pattern=state, method="sequence", steps=observed, unresolved=missing,
                order=list(command["order"]) if patch and not together else [], order_evidence=evidence,
                given=[], changed=changed, questions=[], comparison=command.get("comparison") if patch else None,
                refutations=rejected, patch=patch, **details)
