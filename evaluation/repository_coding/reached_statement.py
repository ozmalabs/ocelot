"""Test a conditional change learned on other objects using only failures and reached statements."""
import argparse
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .binding_transfer import apply
from .repair.fixtures import write
from .repair.select_cases import sha
from .run import require
from .seat_cleanup import FILE, IMPLEMENTATION, PARENT, REVISION, TRACE, run_tests, support
from .transfer.inputs import digest, version

PHRASE = "guard ? ? ?"


def teach(agent):
    lesson = None
    for handler, item, field, verb in (("retire", "reader", "channel", "close"), ("finish", "line", "tune", "play")):
        expression = f"{item}.{field}.{verb}()"
        before = f"def {handler}({item}):\n    start()\n    {expression}\n    end()\n"
        after = before.replace(expression, f"if {item}.{field}:\n        {expression}")
        reply = agent.preview_working_edits("demo.py", after, parent=before, instruction=f"guard {item} {field} {verb}",
                                            lesson_id=lesson, within=True, unit="function_definition.body/*")
        lesson, = reply["lesson_ids"]
    require(reply["pattern"] == "supported", "the demonstrations did not agree")


class Observer:
    """Return all names, outcomes, and visits from the supplied pytest suite."""

    def __init__(self, package, tests, *, extra_checks=0):
        self.package, self.tests = package, tests
        self.extra_checks = extra_checks
        self.suite = digest([package, tests, TRACE])
        self.runs = []

    def run(self, path, source, trace):
        require(path == IMPLEMENTATION, "wrong measurement path")
        tested, failed, visits = run_tests({**self.package, path: source}, self.tests, trace=trace,
                                           extra_checks=self.extra_checks)
        names = {item.attrib["name"] for item in tested}
        result = dict(suite_sha256=self.suite, sources={path: sha(source.encode())},
                      passed=sorted(names - failed.keys()), failed=sorted(failed))
        self.runs.append(dict(**result, visits=visits))
        return result, [dict(check=name, path=path, lines=lines) for name, lines in visits.items()]

    def coverage(self, path, source):
        return self.run(path, source, True)

    def __call__(self, path, source):
        return self.run(path, source, False)[0]


def predict(source, observe):
    with tempfile.TemporaryDirectory() as tmp:
        lesson = Path(tmp) / "lesson"
        with closing(WorldAdapter(seeds=())) as w:
            teach(w)
            w.save(lesson)
        with closing(WorldAdapter.load(lesson)) as w:
            reply = w.complete_working_edit(IMPLEMENTATION, source, PHRASE, checker=observe,
                                            coverage=observe.coverage, within=True, trial_budget=6)
            require(reply["status"] == "preview", str(reply.get("completion")))
            actual = apply(dict(path=IMPLEMENTATION, working=source), reply)
    return reply, actual


# Withhold this case until after both previews have been generated.
PROBE = """

@pytest.mark.asyncio
async def test_stop_sets_an_initialised_event():
    seat = Seat(name="example", seat_index=0, display_index=0, udp_port=7331, api_port=7382)
    event = seat._stop_event = asyncio.Event()
    assert not event.is_set()
    await seat.stop()
    assert event.is_set()
"""


def differences(source, result):
    a, b = source.splitlines(keepends=True), result.splitlines(keepends=True)
    edits = SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    return [(i, j, "".join(b[start:end])) for op, i, j, start, end in edits if op != "equal"]


def run(repo):
    package, tests = support(repo, PARENT), version(repo, PARENT, FILE)
    source = package.pop(IMPLEMENTATION)
    observer = Observer(package, tests)
    reply, proposed = predict(source, observer)
    steps = observer.runs
    require(len(steps) == reply["completion"]["runs"] == 6 and steps[0] == steps[1] and steps[2:4] == steps[4:]
            and len(steps[0]["failed"]) == 6 and len(steps[2]["failed"]) == 6 and not steps[3]["failed"]
            and steps[3]["sources"] == {IMPLEMENTATION: sha(proposed.encode())}, "inconsistent replay")
    # Only now read the historical edit. It is one of several changes
    # to this file. Require an exact region, including the old address.
    reference = version(repo, REVISION, IMPLEMENTATION)
    change, = differences(source, proposed)
    changes = differences(source, reference)
    require(change in changes and proposed != reference, "the historical region differs")
    i, j, _ = change
    lines = source.splitlines(keepends=True)
    deleted = "".join(lines[:i] + lines[j:])
    controls = {}
    for label, text in (("parent", source), ("proposed", proposed), ("deleted", deleted)):
        rows, failures, _ = run_tests({**package, IMPLEMENTATION: text}, tests + PROBE, extra_checks=1)
        missed = "test_stop_sets_an_initialised_event" in failures
        other = len(failures) - int(missed)
        require(missed == (label == "deleted") and other == (6 if label == "parent" else 0),
                f"unexpected control outcome {label}: {list(failures)}")
        controls[label] = dict(original_passed=len(rows) - 1 - other, ready_event_passed=not missed)
    traces = {k: v for k, v in steps[0]["visits"].items() if k in steps[0]["failed"]}
    return dict(revision=REVISION, parent=PARENT, path=IMPLEMENTATION, tests=FILE, examples=2,
                request=PHRASE, completion=reply["instruction"], line=i + 1, addresses=reply["completion"]["location"],
                patch=reply["patch"], before=reply["before"], after=reply["after"], controls=controls,
                exact_regions=1, historical_regions=len(changes), runs=len(steps), reached=traces,
                suite=observer.suite, probe=sha(PROBE.encode()), observations=digest(steps))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", required=True, action="store_true", help="run trusted historical pytest tests")
    args = parser.parse_args()
    print(write(args.output, run(args.repo.resolve())))
