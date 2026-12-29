"""Grade two test orders on the same editor and the same selected tasks."""
import argparse
from pathlib import Path

from ..repair.fixtures import write
from ..run import require
from . import grade, select, submit


def compare(libraries, selection, path, *, dated=False):
    chosen, key = submit.selection(selection, False)
    require(key in (submit.GENERAL, submit.CROSS, submit.LARGE), "expected batched pytest cases")
    require(not dated or key == submit.LARGE, "date check only applies to PyDash")
    entries, metadata = grade.verify(path, chosen["cases"], "order", key)
    modes = {"order": submit.STUDIES["order"]}
    rows = [grade.grade_case(libraries, row, {"order": path}, {"order": entries}, index,
                             dated=dated, channels=modes) for index, row in enumerate(chosen["cases"])]
    return dict(schema="ocelot.behaviour.order.v1", editor=metadata,
                projects=chosen["tips"], setup=select.summary(chosen),
                cases=rows, totals=grade.summarize(rows, modes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("libraries", "selection", "submissions", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pydash-date-ids", action="store_true")
    args = parser.parse_args()
    report = compare(args.libraries, args.selection, args.submissions, dated=args.pydash_date_ids)
    print(write(args.output, report))


if __name__ == "__main__":
    main()
