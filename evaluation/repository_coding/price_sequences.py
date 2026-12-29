"""Controlled Python exercises. Each observation uses trusted unittests on disposable files."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.practice_checks import preview
from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


FILE = "fees.py"
WORDS = ["swap 3 for 6", "swap 7 for 8"]
DEFAULT = ("rush() == 6", "basic() == 3", "heavy() == 8", "light() == 7")
JOINT = ("rush() == basic() == 6", *DEFAULT[2:])
AFTER = (DEFAULT[0], DEFAULT[1], "rush() == 6 and heavy() == 8", DEFAULT[3])
OMITTED = (*DEFAULT, "partner() == 3")
TASKS = {
    "independent": DEFAULT,
    "joint": JOINT,
    "dependent": AFTER,
    "reversed": AFTER,
    "ambiguous": ("max(rush(), basic()) == 6", *DEFAULT[2:]),
    "incompatible": ("rush() == 6", "basic() == 6", "min(rush(), basic()) == 3", *DEFAULT[2:]),
    "incomplete": (*DEFAULT, "tax() == 2"),
    "missing_control": DEFAULT,
    "added_control": OMITTED,
}


def program(order, values):
    functions = [f"def {key}(): return {values[key]}" for key in order]
    return "\n".join([*functions, "def partner(): return rush()", "def tax(): return 1", ""])


def suite(path, assertions):
    header = "from fees import *\nimport unittest\nclass Prices(unittest.TestCase):\n"
    tests = "".join(f"    def test_{i}(self): self.assertTrue({expr})\n" for i, expr in enumerate(assertions))
    path.write_text(header + tests, encoding="utf-8")
    return path


def teach(session):
    with closing(WorldAdapter(seeds=())) as agent:
        result = agent.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                             unit="integer", instruction="swap 1 for 4")
        agent.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                    lesson_id=result["lesson_ids"][0], instruction="swap 2 for 5")
        agent.save(session)


def layouts():
    # Vary both directions of the wanted and protected occurrences.
    for i, positions in enumerate(combinations(range(4), 2)):
        first = iter(("rush", "basic") if i % 2 else ("basic", "rush"))
        second = iter(("light", "heavy") if i % 3 else ("heavy", "light"))
        yield [next(first) if j in positions else next(second) for j in range(4)]


def exercise(folder, session, order, name, *, reorder=False):
    initial = dict(rush=3, basic=3, heavy=7, light=7)
    text = program(order, initial)
    tests = suite(folder / "test_prices.py", TASKS[name])
    instructions = list(reversed(WORDS)) if name == "reversed" else WORDS
    with closing(WorldAdapter.load(session)) as agent:
        edit = preview(agent, {FILE: text}, [tests], steps=instructions, reorder=reorder)
    candidate = study.apply(dict(path=FILE, working=text), edit)
    results = Counter(cases=1, runs=sum(1 + len(r["checks"]["tested"]) for r in edit["steps"])
                      + int(bool(edit["comparison"])))
    results[edit["pattern"]] += 1
    if edit["patch"]:
        expected = program(order, dict(initial, rush=6, basic=6 if name == "joint" else 3, heavy=8))
        results["matches_planned_bytes"] += int(candidate == expected)
        # A hidden caller should keep paying the original price in
        # the missing-control exercise. Apply exactly the emitted patch.
        assertions = OMITTED if name == "missing_control" else TASKS[name]
        with suite_checks({FILE: candidate}, [suite(folder / "test_verify.py", assertions)]) as runner:
            grade = runner.run(None)
        require("invalid" not in grade, "invalid grading run")
        results["failed_review" if grade["failed"] else "passed_review"] += 1
    else:
        require(candidate == text, "partial change")
    return results, (order, name, edit["pattern"], edit["before"], edit["after"])


def challenge(folder, session, order, i):
    text = program(order, dict(rush=3, basic=3, heavy=7, light=7))
    tests = suite(folder / "test_prices.py", DEFAULT)
    extra = suite(folder / "test_review.py", OMITTED)
    saved = folder / f"reviewed-{i}"
    with closing(WorldAdapter.load(session)) as agent:
        proposal = preview(agent, {FILE: text}, [tests], steps=WORDS)
        candidate = study.apply(dict(path=FILE, working=text), proposal)
        evidence = {}
        with suite_checks({FILE: text}, [extra]) as runner:
            for key, code in (("parent", text), ("candidate", candidate)):
                result = runner.run(None if key == "parent" else dict(path=FILE, updated=code))
                require("invalid" not in result, "incomplete review")
                evidence[key] = dict(suite_sha256=runner.suite_sha256, sources={FILE: study.sha(code.encode())},
                                     passed=result["passed"], failed=result["failed"])
        comparison = agent.record_code_checks(proposal["request_id"], **evidence)
        agent.save(saved)
    with closing(WorldAdapter.load(saved)) as restored:
        retried = preview(restored, {FILE: text}, [tests], steps=WORDS)
    require(proposal["patch"] and len(comparison["regressed"]) == 1, "missing caller failure")
    require(not retried["patch"] and retried["refutations"][0]["comparison_id"] == comparison["comparison_id"],
            "lost review")
    return dict(order=order, original=proposal["before"], after=proposal["after"], result=comparison,
                retry=retried["pattern"], review=digest(evidence))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--review", action="store_true", help="submit each missing caller check and try again")
    args = parser.parse_args()
    rows, records = {}, []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        session = folder / "taught"
        teach(session)
        if args.review:
            reviewed = [challenge(folder, session, order, i) for i, order in enumerate(layouts())]
            print(write(args.report, dict(cases=reviewed)))
            return
        for name in TASKS:
            totals = Counter()
            for order in layouts():
                result, row = exercise(folder, session, order, name)
                totals.update(result)
                records.append(row)
            print(name, dict(totals), flush=True)
            rows[name] = dict(totals)
    print(write(args.report, dict(criteria=digest(TASKS), outcomes=digest(records), cases=len(records), rows=rows)))


if __name__ == "__main__":
    main()
