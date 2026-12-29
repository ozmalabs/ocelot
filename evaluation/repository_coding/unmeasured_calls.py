"""Which questions accompany a passing preview when an existing caller changes?"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.practice_checks import preview
from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from . import price_sequences as prices
from .guided_studio import digest, require, study, write


# A hit with no useful assertion is a deliberate control.
WANTS_NEW = (*prices.DEFAULT, "partner() == 6")
CASES = dict(omitted=prices.DEFAULT, preserve=prices.OMITTED, update=WANTS_NEW,
             ignored=(*prices.DEFAULT, "(partner(), True)[1]"),
             positive=(*prices.DEFAULT, "partner() > 0"),
             unrelated_failure=(*prices.DEFAULT, "(partner(), rush() == 6)[1]"),
             combined=(*WANTS_NEW, "(partner(), True)[1]"))


def measure(folder, session, layout, supplied):
    source = prices.program(layout, dict(rush=3, basic=3, heavy=7, light=7))
    tests = prices.suite(folder / "test_public.py", CASES[supplied])
    with closing(WorldAdapter.load(session)) as agent:
        edit = preview(agent, {prices.FILE: source}, [tests], steps=prices.WORDS)
    after = study.apply(dict(path=prices.FILE, working=source), edit)
    runs = sum(1 + len(s["checks"]["tested"]) for s in edit["steps"]) + int(bool(edit["comparison"]))
    questions = edit.get("call_review", {}).get("sites", [])
    passing = edit.get("call_review", {}).get("passing_only", [])
    grade = {}
    if edit["patch"]:
        for intent in ("preserve", "update"):
            extra = prices.suite(folder / "test_partner.py", CASES[intent])
            with suite_checks({prices.FILE: after}, [extra]) as checks:
                record = checks.run(None)
            require("invalid" not in record, "incomplete extra tests")
            grade[intent] = record["failed"]
    else:
        require(source == after and not questions and not passing, "partial proposal or unsupported question")
    return dict(layout=layout, before=edit["before"], after=edit["after"], runs=runs, pattern=edit["pattern"],
                questions=questions, passing_only=passing, review=grade)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        session = folder / "trained"
        prices.teach(session)
        results = {name: [measure(folder, session, layout, name) for layout in prices.layouts()] for name in CASES}
    saved = Path(__file__).parents[1] / "reports/ocelot_native_20261229/price-reviews.json"
    earlier = json.loads(saved.read_bytes())["cases"]
    matches = sum((a["order"], a["original"], a["after"]) == (b["layout"], b["before"], b["after"])
                  for a, b in zip(earlier, results["omitted"], strict=True))
    report = {}
    for name, rows in results.items():
        status = Counter(r["pattern"] for r in rows)
        counted = Counter(k for row in rows for k, failed in row["review"].items() if not failed)
        report[name] = dict(status=status, questions=sum(len(r["questions"]) for r in rows),
                            passing_only=sum(len(r["passing_only"]) for r in rows),
                            runs=sum(r["runs"] for r in rows), accepted=counted, first=rows[0], evidence=digest(rows),
                            without_advice=digest([dict(row, passing_only=[]) for row in rows]))
        print(name, dict(status), report[name]["questions"], report[name]["passing_only"], dict(counted), flush=True)
    print(write(args.report, dict(matches=matches, trials=report)))


if __name__ == "__main__":
    main()
