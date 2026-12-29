"""I/O for opt-in checks of the versions requested by a binding experiment."""
import hashlib

from domains import binding_transfer


def preview(agent, sources, tests, *, steps=None, reorder=False, **options):
    """Run only test files explicitly supplied for this Python preview."""
    from domains.repository_checks import suite_checks

    path, = sources
    if not path.endswith(".py"):
        raise ValueError("use --test-edits with a Python source file")
    with suite_checks(sources, tests) as suite:
        def observe(name, text):
            pin = hashlib.sha256(text.encode()).hexdigest()
            revision = None if text == sources[name] else dict(path=name, updated=text)
            result = suite.run(revision)
            if "invalid" in result:
                raise ValueError(f"incomplete test run: {result['invalid']}")
            return dict(sources={name: pin}, suite_sha256=suite.suite_sha256,
                        passed=result["passed"], failed=result["failed"])

        if steps is not None:
            return agent.preview_edit_sequence(path, sources[path], steps, checker=observe, reorder=reorder)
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
            required = {i: p.get("result_groups", ()) for i, p in chosen.items()}
            text = render(path, replacements, boundaries, required_groups=required)
            readings.append(dict(group=group, sha256=hashlib.sha256(text.encode()).hexdigest(),
                                 report=read(checker, path, text)))
        world.s.set_attr(trial, "readings", readings)
        world.s.tick(max_steps=1024)
        if world.s.node(trial)["attrs"].get("readings") is not None:
            raise ValueError("incomplete test batch or changed files, suite, checks or lesson")
    result = world.s.node(request)["attrs"]
    if not result.get("effect") or not result.get("outcome"):
        raise ValueError("the graph did not finish checking the placements")
    return result


def describe(effect, parent, position):
    def sites(group):
        return [position(i) for i in group]

    return dict(status=effect["status"], count=effect["count"], suite_sha256=parent["suite_sha256"],
                failed=parent["failed"], passed=parent["passed"],
                tested=[dict(sites=sites(r["group"]), sha256=r["sha256"], failed=r["failed"])
                        for r in effect["tested"]], matches=[sites(group) for group in effect["matches"]])
