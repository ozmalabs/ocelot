"""I/O for opt-in checks of the versions requested by a binding experiment."""
import hashlib

from domains import binding_transfer


class SuiteObserver:
    """Retain only the initial coverage already collected by the trusted runner."""

    def __init__(self, suite, original):
        self.suite, self.original = suite, original
        self.parent = self.traces = None

    def __call__(self, name, text):
        pin = hashlib.sha256(text.encode()).hexdigest()
        revision = None if text == self.original else dict(path=name, updated=text)
        result = self.suite.run(revision)
        if "invalid" in result:
            raise ValueError(f"incomplete test run: {result['invalid']}")
        report = dict(sources={name: pin}, suite_sha256=self.suite.suite_sha256,
                      passed=result["passed"], failed=result["failed"])
        if revision is None and self.parent is None:
            self.parent, self.traces = binding_transfer._checks(report), result["traces"]
        return report


def callers(world, request, checker, path, updated):
    if not isinstance(checker, SuiteObserver):
        return {}
    from domains import practice_callers

    review = practice_callers.inspect(world, request, path, checker.original, updated, checker.parent, checker.traces)
    return dict(call_review=review)


def preview(agent, sources, tests, *, steps=None, reorder=False, together=False, ask_sequence=None, **options):
    """Run only test files explicitly supplied for this Python preview."""
    from domains.repository_checks import suite_checks

    path, = sources
    if not path.endswith(".py"):
        raise ValueError("use --test-edits with a Python source file")
    if steps is not None and ask_sequence is not None:
        raise ValueError("choose explicit steps or a learned instruction")
    if steps is None and (together or reorder):
        raise ValueError("supply a sequence before requesting joint checks or reordering")
    with suite_checks(sources, tests) as suite:
        observe = SuiteObserver(suite, sources[path])
        if ask_sequence is not None:
            return agent.preview_taught_edits(path, sources[path], ask_sequence, checker=observe, **options)
        if steps is not None:
            return agent.preview_edit_sequence(path, sources[path], steps, checker=observe,
                                               reorder=reorder, together=together)
        return agent.preview_working_edits(path, sources[path], checker=observe, **options)


def read(checker, path, source):
    report = binding_transfer._checks(checker(path, source))
    if len(report["passed"]) + len(report["failed"]) > 128:
        raise ValueError("use up to 128 checks per placement experiment")
    return report


def respond(world, request, path, inputs, render, checker):
    trial, = world.inner.neighbours(request, "checks_effect")
    try:
        return _respond(world, request, trial, path, inputs, render, checker)
    except BaseException:
        # An interrupted observation cannot be resumed on a later tick.
        # The request retains its testing flag and needs an effect to finish.
        world.s.remove_edge(request, "checks_effect", trial)
        world.s.set_attr(trial, "readings", None)
        raise


def _respond(world, request, trial, path, inputs, render, checker):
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
            text = render(path, replacements, boundaries, required_groups=required)
            if len(group) == 1 and path.endswith(".py"):
                singles[group[0]] = text
            pin = hashlib.sha256(text.encode()).hexdigest()
            row = dict(group=group, sha256=pin, report=read(checker, path, text))
            if pending["phase"] == "sample":
                row["span"] = checker.record(pin, text)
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
            data = function_practice.read_contrast(
                world, document["path"], original, singles[i], document["lines"][i])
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
                tested=[dict(sites=sites(r["group"]), sha256=r["sha256"], failed=r["failed"])
                        for r in effect["tested"]], matches=[sites(group) for group in effect["matches"]])
