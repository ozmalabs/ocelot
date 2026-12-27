"""Compare a local rerun with an exposed case, without running the editor again."""
import argparse
import json
from pathlib import Path

from domains.repository_checks import sha
from .inputs import digest

REPORTS = Path(__file__).resolve().parents[2] / "reports"
VALIDATION = REPORTS / "ocelot_transfer_20261227/validation.json"


def without_elapsed(item):
    if isinstance(item, list):
        return [without_elapsed(value) for value in item]
    if isinstance(item, dict):
        return {name: without_elapsed(value) for name, value in item.items() if name != "elapsed_seconds"}
    return item


def comparable(data, family):
    """Keep outcomes, source and proposal hashes, controls and the budgets that were spent."""
    record = json.loads(data)
    if family == "django":
        for key in ("editor_revision", "editor_sha256"):
            del record["config"][key]
        for row in record["cases"]:
            del row["answers_sha256"]
            for attempt in row["attempts"].values():
                attempt.pop("milliseconds", None)
                attempt.pop("candidates", None)
    elif family in ("pilot", "sibling", "sdk_test"):
        del record["engine_sha256"]
        if family == "sdk_test":
            del record["snapshots"]
        if family == "pilot":
            for key in ("revision", "editor_inputs_sha256", "taught_growth", "repeated_growth"):
                record.pop(key, None)
            if "inputs" in record:
                changed = {"domains/repository_coding.py", "domains/repository_snapshot.py",
                           "substrate/world_adapter.py", "runners/coding/Cargo.toml", "runners/coding/Cargo.lock"}
                record["inputs"] = {k: v for k, v in record["inputs"].items()
                                    if k not in changed and not k.startswith("runners/coding/src/")}
            record["cases"] = without_elapsed(record["cases"])
    else:
        raise ValueError("unknown comparison family")
    return digest(record)


def check(row, rerun=None):
    family = row["omissions"]
    reference = (REPORTS / row["reference"]).read_bytes()
    if (sha(reference) != row["reference_sha256"]
            or comparable(reference, family) != row["comparable_sha256"]):
        raise ValueError("the archived reference changed")
    if rerun is not None and comparable(rerun.read_bytes(), family) != row["comparable_sha256"]:
        raise ValueError("the local outcome differs from the reference")


def main():
    rows = json.loads(VALIDATION.read_bytes())["comparisons"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=sorted(rows))
    parser.add_argument("rerun", type=Path)
    args = parser.parse_args()
    try:
        check(rows[args.name], args.rerun)
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(args.name, "matches on the compared fields")


if __name__ == "__main__":
    main()
