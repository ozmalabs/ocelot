"""Grade the same editor and public tests with and without one additional observation."""
import argparse
from pathlib import Path

from ..repair.fixtures import write
from ..run import require
from . import grade, select, submit


def compare(libraries, selection, path, role, *, dated=False):
    chosen, key = submit.selection(selection, False)
    require(role in ("order", "records", "assertions"), "choose a paired comparison")
    if role == "order":
        require(key in (submit.GENERAL, submit.CROSS, submit.LARGE), "expected batched pytest cases")
    require(not dated or key == submit.LARGE, "date check only applies to PyDash")
    entries, metadata = grade.verify(path, chosen["cases"], role, key)
    modes = {role: submit.STUDIES[role]}
    rows = [grade.grade_case(libraries, row, {role: path}, {role: entries}, index,
                             dated=dated, channels=modes) for index, row in enumerate(chosen["cases"])]
    return dict(schema=f"ocelot.behaviour.{role}.v1", editor=metadata,
                projects=chosen["tips"], setup=select.summary(chosen),
                cases=rows, totals=grade.summarize(rows, modes))


def main(role=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("libraries", "selection", "submissions", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    if role is None:
        parser.add_argument("--role", choices=("records", "assertions", "order"), required=True)
    parser.add_argument("--pydash-date-ids", action="store_true")
    args = parser.parse_args()
    report = compare(args.libraries, args.selection, args.submissions, role or args.role, dated=args.pydash_date_ids)
    print(write(args.output, report))


if __name__ == "__main__":
    main()
