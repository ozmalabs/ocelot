"""Compare a supplied order with permission to postpone steps on two trusted exercises."""
import argparse
import json
from collections import Counter
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from . import price_sequences
from .checked_sequence import PLAN, attempt, teach, teaching
from .guided_studio import PARENT, TARGET, digest, require, study, write
from .studio_sequence import SCENE, SUITES, measure


def price(root, reorder):
    session = root / "prices"
    price_sequences.teach(session)
    rows, trials = {}, []
    for task in price_sequences.TASKS:
        counts = Counter()
        for layout in price_sequences.layouts():
            result, row = price_sequences.exercise(root, session, layout, task, reorder=reorder)
            counts.update(result)
            trials.append(row)
        rows[task] = dict(counts)
        print(task, rows[task], flush=True)
    return dict(rows=rows, outcomes=digest(trials))


def schedule(studio, root, proposals):
    original = study.version(studio, PARENT, TARGET)
    available = teaching()
    lessons = {key: available[key] for key in PLAN}
    session = root / "taught"
    ids = teach(lessons, session)
    outputs = {}
    cases = {}
    for reorder in (False, True):
        name = "postpone" if reorder else "strict"
        cases[name] = []
        for order in permutations(PLAN):
            actual, report = attempt(session, ids, list(order), original, reorder=reorder)
            successful = [s["lesson"] for s in report["steps"] if s["status"] == "selected"]
            require(len(report["steps"]) <= (15 if reorder else 5), "too many attempts")
            if report["status"] == "preview":
                require(sorted(successful) == sorted(PLAN), "skipped an instruction")
                outputs[report["final"]] = actual
            else:
                require(actual == original, "partial change escaped")
            cases[name].append(report)

    # Look at the earlier result only after both groups have finished.
    previous = Path(__file__).parents[1] / "reports/ocelot_native_20261229/checked-sequence.json"
    earlier = json.loads(previous.read_bytes())["main"]["final"]
    compared = {}
    for key, group in cases.items():
        emitted = [r for r in group if r["status"] == "preview"]
        runs = [r["runs"] for r in group]
        attempted = [s["status"] for r in group for s in r["steps"]]
        compared[key] = dict(cases=len(group), status=dict(Counter(r["status"] for r in group)),
                             recovered=sum(r["final"] == earlier for r in emitted),
                             versions=dict(Counter(r["final"] for r in emitted)),
                             attempts=dict(Counter(attempted)), measurements=sum(runs),
                             minimum=min(runs), maximum=max(runs), evidence=digest(group))
    checked = {}
    for pin, code in outputs.items():
        checked[pin] = measure(TARGET, code, SCENE, *SUITES["guard"])
        if proposals:
            (proposals / (pin + ".mjs")).write_text(code)
    strict, retry = cases.values()
    changes = Counter((s["status"], r["status"]) for s, r in zip(strict, retry, strict=True))
    return dict(lessons=digest(lessons), previous=earlier, checks=checked, results=compared,
                paired=[dict(strict=s, postpone=r, count=n) for (s, r), n in sorted(changes.items())])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--proposals", type=Path, help="save each distinct Studio version in this new folder")
    args = parser.parse_args()
    if args.proposals:
        args.proposals.mkdir()
    with TemporaryDirectory() as work:
        parent = Path(work)
        prices = {}
        for name in ("strict", "postpone"):
            folder = parent / name
            folder.mkdir()
            prices[name] = price(folder, name == "postpone")
        studio = schedule(args.studio, parent, args.proposals)
    print(write(args.result, dict(prices=prices, studio=studio)))


if __name__ == "__main__":
    main()
