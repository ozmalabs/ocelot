"""I/O for opt-in checks of the versions requested by a binding experiment."""
from contextlib import contextmanager
import hashlib

from domains import binding_transfer
from domains.repository_snapshot import MAX_COMPARISON_FILES


def _pins(sources):
    return {path: hashlib.sha256(text.encode()).hexdigest() for path, text in sources.items()}


def _report(suite, result, pins):
    if "invalid" in result:
        raise ValueError(f"incomplete test run: {result['invalid']}")
    return dict(sources=pins, suite_sha256=suite.suite_sha256, passed=result["passed"], failed=result["failed"])


class SuiteObserver:
    """Retain only the initial coverage already collected by the trusted runner."""

    def __init__(self, suite, original, *, calls=False):
        self.suite, self.original = suite, original
        self.calls = calls
        self.parent = self.traces = None

    def coverage(self, name, text):
        if text == self.original:
            result = self.suite.run(None)
        elif self.calls:
            result = self.suite.measure(dict(path=name, updated=text), trace=True)
        else:
            raise ValueError("collect coverage on the original source")
        return _report(self.suite, result, _pins({name: text})), result["traces"]

    def __call__(self, name, text):
        pin = hashlib.sha256(text.encode()).hexdigest()
        revision = None if text == self.original else dict(path=name, updated=text)
        result = self.suite.run(revision)
        report = _report(self.suite, result, {name: pin})
        if revision is None and self.parent is None:
            self.parent, self.traces = binding_transfer._checks(report), result["traces"]
        return report


class LastVersion:
    """Keep the last single-file reading available to the graph by digest."""

    def __init__(self, checker):
        self.checker = checker
        self.name = self.text = None

    def __call__(self, name, text):
        self.name, self.text = name, text
        return self.checker(name, text)

    def read(self, name, digest):
        if name != self.name or hashlib.sha256(self.text.encode()).hexdigest() != digest:
            raise ValueError("the requested intermediate version is unavailable")
        return self.text


def callers(world, request, checker, path, updated):
    if isinstance(checker, LastVersion):
        checker = checker.checker
    if not isinstance(checker, SuiteObserver):
        return {}
    from domains import practice_callers

    review = practice_callers.inspect(world, request, path, checker.original, updated, checker.parent, checker.traces)
    return dict(call_review=review)


class SuiteFiles:
    """Supply full snapshots and expand the runner's sparse coverage records."""

    def __init__(self, suite, sources):
        self.suite, self.original = suite, dict(sources)

    def __call__(self, snapshot):
        return _report(self.suite, self.suite.run_files(snapshot), _pins(snapshot))

    def coverage(self, snapshot):
        if snapshot != self.original:
            raise ValueError("collect coverage on the original sources")
        result = self.suite.run(None)
        report = _report(self.suite, result, _pins(snapshot))
        rows = list(result["traces"])
        seen = {(row["check"], row["path"]) for row in rows}
        rows.extend(dict(check=name, path=path, lines=[])
                    for name in result["passed"] + result["failed"]
                    for path in snapshot if (name, path) not in seen)
        return report, rows


@contextmanager
def _observe(sources, tests, *, positions=False, calls=False, support=None):
    from domains.repository_checks import suite_checks

    if not sources or not all(path.endswith(".py") for path in sources):
        raise ValueError("use --test-edits with Python source files")
    with suite_checks(sources, tests, positions=positions, calls=calls, support=support) as suite:
        if len(sources) > 1:
            yield SuiteFiles(suite, sources)
        else:
            yield SuiteObserver(suite, next(iter(sources.values())), calls=calls)


def _edit_observer(sources, tests, support=None):
    # The Python-only runtime can run without the Node adapter.
    if sources and not any(path.endswith(".py") for path in sources):
        if support:
            raise ValueError("test support requires Python sources")
        from contextlib import nullcontext
        from domains import node_checks

        if all(path.endswith(node_checks.EXTENSIONS) for path in sources):
            return nullcontext(node_checks.observer(sources, tests))
    return _observe(sources, tests, support=support)


def _confirm(staged, sources, tests, answer, *, support=None):
    """Only for a private CLI load. A failed trial must discard its temporary teaching."""
    from domains.code_practice import preview_files

    with _edit_observer(sources, tests, support) as observe:
        if len(sources) > 1:
            return preview_files(staged, sources, answer=answer, check_files=observe)
        return preview_files(staged, sources, answer=answer, checker=observe)


def preview(agent, sources, tests, *, steps=None, reorder=False, together=False, ask_sequence=None, support=None,
            **options):
    """Use the supplied trusted tests with the graph's requested source versions."""
    if steps is not None and ask_sequence is not None:
        raise ValueError("choose explicit steps or a learned instruction")
    if steps is None and (together or reorder):
        raise ValueError("supply a sequence before requesting joint checks or reordering")
    with _edit_observer(sources, tests, support) as observe:
        if len(sources) > 1:
            if steps is not None or ask_sequence is not None:
                return agent.preview_file_sequence(sources, steps, check_files=observe, instruction=ask_sequence,
                                                   reorder=reorder, together=together, **options)
            return agent.preview_working_files(sources, check_files=observe, **options)
        path, = sources
        if ask_sequence is not None:
            return agent.preview_taught_edits(path, sources[path], ask_sequence, checker=observe, **options)
        if steps is not None:
            return agent.preview_edit_sequence(path, sources[path], steps, checker=observe,
                                               reorder=reorder, together=together, **options)
        return agent.preview_working_edits(path, sources[path], checker=observe, **options)


def read(checker, *args, limit=16):
    report = binding_transfer._checks(checker(*args), limit=limit)
    if len(report["passed"]) + len(report["failed"]) > 128:
        raise ValueError("use up to 128 checks per placement experiment")
    return report


def read_snapshot(checker, sources):
    if len(sources) == 1:
        path, = sources
        return read(checker, path, sources[path])
    return read(checker, dict(sources), limit=MAX_COMPARISON_FILES if len(sources) > 16 else 16)


def respond(world, request, sources, paths, inputs, rows, render, checker):
    trial, = world.inner.neighbours(request, "checks_effect")
    try:
        return _respond(world, request, trial, sources, paths, inputs, rows, render, checker)
    except BaseException:
        # An interrupted observation cannot be resumed on a later tick.
        # The request retains its testing flag and needs an effect to finish.
        world.s.remove_edge(request, "checks_effect", trial)
        world.s.set_attr(trial, "readings", None)
        raise


def _respond(world, request, trial, sources, paths, inputs, rows, render, checker):
    singles = {}
    for _ in range(2):
        pending = world.s.node(trial)["attrs"]
        if not pending.get("groups"):
            break
        proposals = {entry["index"]: entry["proposal"] for entry in pending["options"]}
        readings = []
        for group in pending["groups"]:
            chosen = {inputs[i]: proposals[i] for i in group}
            replacements = {i: p["output"] for i, p in chosen.items()}
            boundaries = [(i, p["boundary"]) for i, p in chosen.items() if "boundary" in p]
            required = {i: p["window"]["groups"] if "window" in p else p.get("result_groups", ())
                        for i, p in chosen.items()}
            captures = {i: p["window"]["capture"] for i, p in chosen.items() if p.get("window", {}).get("capture")}
            snapshot = dict(sources)
            path = paths[inputs[group[0]]]
            for name in dict.fromkeys(paths[i] for i in chosen):
                snapshot[name] = render(name, replacements, boundaries, required_groups=required, captures=captures)
            if len(group) == 1 and path.endswith(".py"):
                singles[group[0]] = (path, snapshot[path])
            pins = _pins(snapshot)
            row = dict(group=group, sources=binding_transfer._sources(pins.items()),
                       report=read_snapshot(checker, snapshot))
            if len(sources) == 1:
                row["sha256"] = pins[path]
            if pending["phase"] == "sample":
                row["span"] = checker.record(path, pins[path], snapshot[path], rows[inputs[group[0]]].extent)
            readings.append(row)
        world.s.set_attr(trial, "readings", readings)
        world.s.tick(max_steps=1024)
        if world.s.node(trial)["attrs"].get("readings") is not None:
            raise ValueError("incomplete test batch or changed files, suite, checks or lesson")
    result = world.s.node(request)["attrs"]
    if not result.get("effect") or not result.get("outcome"):
        raise ValueError("the graph did not finish checking the placements")
    return result, singles


def contrast(world, request, document, effect, original, singles):
    """Read just the versions the graph marked as indistinguishable so far."""
    from domains import function_practice

    readings = {}
    for item in effect["unchanged_outcomes"]:
        i = item["index"]
        try:
            path, alternative = singles[i]
            data = function_practice.read_contrast(world, path, original[path], alternative, document["lines"][i])
        except (ValueError, RecursionError, SyntaxError):
            continue  # The warning is still useful outside the integer grammar.
        readings[i] = binding_transfer._add(world, request, "inspect_binding_site", "BindingContrast",
                                             index=i, **data)
    if readings:
        world.s.tick(max_steps=1024)
    return {i: result for i, node in readings.items() if (result := world.s.node(node)["attrs"].get("question"))}


def describe(effect, parent, position, probes):
    def sites(group):
        return [position(i) for i in group]

    details = {}
    if effect.get("unchanged_outcomes"):
        details["unchanged_outcomes"] = [
            dict(site=position(m["index"]), comparisons=m["comparisons"], **probes.get(m["index"], {}))
            for m in effect["unchanged_outcomes"]]
    return dict(status=effect["status"], count=effect["count"], suite_sha256=parent["suite_sha256"], **details,
                failed=parent["failed"], passed=parent["passed"],
                tested=[dict(sites=sites(r["group"]), **{k: v for k, v in r.items() if k != "group"})
                        for r in effect["tested"]], matches=[sites(group) for group in effect["matches"]])
