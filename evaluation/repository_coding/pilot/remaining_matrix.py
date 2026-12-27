"""Cross the two instructed plans with both editors on unchanged and renamed parent inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from unittest.mock import patch

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.pilot import development as d, remaining
from evaluation.repository_coding.run import ROOT, digest, git, require

FIRST = ROOT / "evaluation/reports/ocelot_coding_remaining_first_20261226.json"
CHECKED = ROOT / "evaluation/reports/ocelot_coding_remaining_20261226.json"


def plan_at(revision, name, row):
    path = remaining.PLANS / f"{name}.json"
    raw = git(ROOT, "show", f"{revision}:{path.relative_to(ROOT)}")
    require(row["id"] == name and row["plan_sha256"] == digest(raw), "unsealed plan")
    return json.loads(raw)


def run(siblings, before):
    first = json.loads(FIRST.read_bytes())
    latest = json.loads(CHECKED.read_bytes())
    require(latest["executed"] and not first["executed"], "expected proposals and checks")
    result = {
        "schema": "ocelot.remaining_matrix.v1",
        "scope": "Same repository and instruction transport for both native editors. Exact patch "
                 "agreement with a tested plan is required to reuse its observation. Both plans "
                 "were written after seeing the historical solutions.",
        "first_sha256": digest(FIRST.read_bytes()), "checked_sha256": digest(CHECKED.read_bytes()),
        "driver_sha256": digest(Path(__file__).read_bytes()),
        "baseline_sha256": digest(before.read_bytes()), "current_sha256": digest(coding._ENGINE.read_bytes()),
        "cases": [],
    }
    cases = [t for t in json.loads(d.CONTRACTS.read_bytes())["cases"] if t["id"] in remaining.RENAMES]
    for case, original, verified in zip(cases, first["cases"], latest["cases"], strict=True):
        name, path = case["id"], case["paths"][0]
        plans = {"initial": plan_at(first["revision"], name, original),
                 "revised": plan_at(latest["revision"], name, verified)}
        rev, files, _ = read_commit(siblings / case["repo"], case["parent"], include_html=False)
        require(rev == original["parent"] == verified["parent"], "wrong revision")
        renamed, _ = remaining.variants(name, files[path])
        row = {"id": name, "plan_changed": plans["initial"] != plans["revised"]}
        for variant, source in [("supervised", files[path]), ("renamed", renamed)]:
            expected = verified[variant]
            require(expected["comparison"]["status"] == "improved" and not expected["checks"]["failed"],
                    "missing verified candidate")
            runs = {}
            for build, editor in [("baseline", before), ("current", coding._ENGINE)]:
                for kind, plan in plans.items():
                    with patch.object(coding, "_ENGINE", editor):
                        prediction, changed, diff = d.generate(case, {**files, path: source}, plan)
                    require(prediction["corpus_sha256"] == expected["corpus_sha256"], "changed snapshot")
                    if (build, kind) in (("baseline", "initial"), ("current", "revised")):
                        record = original[variant] if build == "baseline" else expected
                        require(all(record[k] == v for k, v in prediction.items() if k != "elapsed_ms"),
                                "changed historical prediction")
                    same = list(changed) == [path] and diff == expected["patch"]
                    if same:
                        require(digest(changed[path].encode()) == expected["after"], "different target")
                    if (build, kind) == ("current", "revised"):
                        row[variant + "_sha256"] = digest(changed[path].encode())
                        if variant == "supervised":
                            pattern, substitution, _ = remaining.RENAMES[name]
                            translated = re.sub(pattern, substitution, changed[path])
                        else:
                            require(translated == changed[path], "other changes besides the local rename")
                    runs[f"{build}_{kind}"] = {"status": prediction["status"], "reason": prediction["reason"],
                                             "patch_sha256": prediction["patch_sha256"], "exact": same}
            row[variant] = runs
        result["cases"].append(row)
        print(name, {key: r["exact"] for key, r in row["supervised"].items()}, flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-engine", type=Path, required=True,
                        help="trusted local build of ocelot-code at 3972863b")
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.siblings.resolve(), args.baseline_engine.resolve())
    args.report.write_text(json.dumps(result, indent=2) + "\n")
