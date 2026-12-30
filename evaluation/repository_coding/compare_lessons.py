"""Let the saved lessons compete on one inspected failure without naming an operation."""
import argparse
from contextlib import closing
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .binding_transfer import apply
from .reached_statement import Observer, PROBE, differences, teach as teach_guard
from .repair.fixtures import write
from .repair.select_cases import sha
from .run import require
from .seat_cleanup import FILE, IMPLEMENTATION, PARENT, REVISION, run_tests, support
from .transfer.inputs import digest, version


def teach_call(w, label, replacement):
    lesson = None
    for title, obj, field, action in (("wake", "fan", "motor", "stop"), ("walk", "lock", "bolt", "test")):
        call = f"{obj}.{field}.{action}()"
        before = f"def {title}({obj}):\n    start()\n    {call}\n    end()\n"
        after = before.replace(call, replacement.format(obj=obj, field=field, call=call))
        reply = w.preview_working_edits("demo.py", after, parent=before, instruction=f"{label} {obj} {field} {action}",
                                        lesson_id=lesson, within=True, unit="function_definition.body/*")
        lesson, = reply["lesson_ids"]
    require(reply["pattern"] == "supported", f"{label} lesson failed")


def teach_order(w):
    lesson = None
    for a, b in (("rock", "tree"), ("bolt", "car")):
        before = f"def pick_{a}({a}, {b}):\n    start()\n    join({a}, {b})\n    end()\n"
        after = before.replace(f"join({a}, {b})", f"join({b}, {a})")
        reply = w.preview_working_edits("demo.py", after, parent=before, instruction=f"lead with {b} before {a}",
                                        lesson_id=lesson, within=True, unit="function_definition.body/*")
        lesson, = reply["lesson_ids"]
    require(reply["pattern"] == "supported", "ordering lesson failed")


def teach(w, *, reverse=False):
    demonstrations = (teach_guard, lambda a: teach_call(a, "forget", "{obj}.{field} = None"),
                      lambda a: teach_call(a, "leave", "if {obj}.{field} is None:\n        return\n    {call}"),
                      teach_order)
    for lesson in reversed(demonstrations) if reverse else demonstrations:
        lesson(w)


def compare(state, package, tests, source, added):
    observer = Observer(package, tests + (PROBE if added else ""), extra_checks=int(added))
    with closing(WorldAdapter.load(state)) as w:
        reply = w.compare_working_lessons(IMPLEMENTATION, source, checker=observer, coverage=observer.coverage,
                                          trial_budget=18)
    report = reply["lesson_comparison"]
    require(report["total"] == report["eligible"] == 4 and len(observer.runs) == report["runs"] == 14,
            "unexpected trial set")
    require(report["status"] == ("selected" if added else "ambiguous"), str(report))
    require(bool(reply["patch"]) == added and report["distinct"] == (1 if added else 2), "unjustified selection")
    actual = apply(dict(path=IMPLEMENTATION, working=source), reply)
    return actual, dict(trials=report["alternatives"], status=report["status"], outputs=report["distinct"],
                        runs=report["runs"], budget=report["budget"], failed=[r["failed"] for r in observer.runs],
                        instruction=reply.get("instruction"), patch=reply["patch"], after=reply["after"],
                        suite=observer.suite, observations=digest(observer.runs))


# Held out from both comparisons. Exercise the two paths together.
WAITING = """

@pytest.mark.asyncio
async def test_waiter_notified_and_runner_cleaned_up():
    seat = Seat(name="example", seat_index=0, display_index=0, udp_port=7331, api_port=7382)
    event = seat._stop_event = asyncio.Event()
    runner = seat._runner = AsyncMock()
    waiting = asyncio.create_task(event.wait())
    await asyncio.sleep(0)
    assert not waiting.done()
    await seat.stop()
    assert await asyncio.wait_for(waiting, timeout=2)
    await seat.stop()
    runner.cleanup.assert_awaited_once()
    assert seat._runner is None
"""


def run(repo):
    package, tests = support(repo, PARENT), version(repo, PARENT, FILE)
    source = package.pop(IMPLEMENTATION)
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp) / "lessons"
        with closing(WorldAdapter(seeds=())) as teacher:
            teach(teacher)
            teacher.save(state)
        kept, first = compare(state, package, tests, source, False)
        proposed, second = compare(state, package, tests, source, True)
        with closing(WorldAdapter(seeds=())) as teacher:
            teach(teacher, reverse=True)
            reverse = Path(tmp) / "other"
            teacher.save(reverse)
        again, last = compare(reverse, package, tests, source, True)
    require(first["after"] == sha(source.encode()) and kept == source, "failed to withhold competing edits")
    require(again == proposed and last == second, "teaching order affected the comparison")
    change, = differences(source, proposed)
    require(change in differences(source, version(repo, REVISION, IMPLEMENTATION)), "wrong region")
    rows, failures, _ = run_tests({**package, IMPLEMENTATION: proposed}, tests + PROBE + WAITING, extra_checks=2)
    require(not failures, str(list(failures)))
    return dict(parent=PARENT, revision=REVISION, file=IMPLEMENTATION, tests=FILE, examples=8,
                original=first, added_check=second, reverse_replay=digest(last), held=sha(WAITING.encode()),
                independent_run=dict(passed=len(rows), new=1), supplied_check=sha(PROBE.encode()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", required=True, action="store_true", help="execute the trusted project tests")
    args = parser.parse_args()
    print(write(args.output, run(args.repo.resolve())))
