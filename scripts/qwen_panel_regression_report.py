#!/usr/bin/env python3
"""Compare a new frozen panel report against the frozen 50/95 baseline."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path

BASELINE = Path("evaluation/reports/qwen_persistent_profile_migration_post_panel_20261217.json")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(row: dict) -> tuple:
    return (str(row.get("dimension") or ""),
            str(row.get("scenario") or ""),
            str(row.get("prompt") or ""))


def compare(new_path: Path, baseline_path: Path) -> dict:
    new = json.loads(new_path.read_text(encoding="utf-8"))
    old = json.loads(baseline_path.read_text(encoding="utf-8"))
    old_by = {}
    for row in old.get("cases", []):
        old_by.setdefault(_key(row), []).append(row)
    matched = []
    regressions = []
    preserved = []
    fixed = []
    new_failures = []
    unmatched_new = []
    for row in new.get("cases", []):
        key = _key(row)
        old_rows = old_by.get(key)
        if not old_rows:
            unmatched_new.append({"dimension": row.get("dimension"),
                                  "scenario": row.get("scenario"),
                                  "passed": bool(row.get("passed")),
                                  "failure": row.get("failure")})
            if not row.get("passed"):
                new_failures.append({"dimension": row.get("dimension"),
                                     "scenario": row.get("scenario"),
                                     "failure": row.get("failure"),
                                     "reply": str(row.get("reply") or "")[:200]})
            continue
        old_row = old_rows[0]
        matched.append(key)
        entry = {
            "dimension": row.get("dimension"), "scenario": row.get("scenario"),
            "prompt": str(row.get("prompt") or "")[:220],
            "old_passed": bool(old_row.get("passed")),
            "new_passed": bool(row.get("passed")),
            "old_failure": old_row.get("failure"),
            "new_failure": row.get("failure"),
            "reply": str(row.get("reply") or "")[:240],
        }
        if old_row.get("passed") and row.get("passed"):
            preserved.append(entry)
        elif old_row.get("passed") and not row.get("passed"):
            regressions.append(entry)
        elif not old_row.get("passed") and row.get("passed"):
            fixed.append(entry)
        elif not row.get("passed"):
            new_failures.append(entry)
    old_passed_keys = {_key(r) for r in old.get("cases", []) if r.get("passed")}
    old_dims = collections.Counter(
        str(r.get("dimension") or "") for r in old.get("cases", [])
        if r.get("passed"))
    new_dims = collections.Counter(
        str(r.get("dimension") or "") for r in new.get("cases", [])
        if r.get("passed"))
    dimension_regressions = [
        {"dimension": dim, "old_passed": count,
         "new_passed": new_dims.get(dim, 0)}
        for dim, count in sorted(old_dims.items())
        if new_dims.get(dim, 0) < count]
    new_passed = new.get("summary", {}).get("passed", 0)
    new_total = new.get("summary", {}).get("total", 0)
    summary = new.get("summary", {})
    targets = {
        "passed_ge_70": new_passed >= 70,
        "complete_turns_ge_12": summary.get("bulk_turns_passed", 0) >= 12,
        "sub_asks_ge_34": summary.get("bulk_subtasks_passed", 0) >= 34,
        "mixed_ge_2": summary.get("mixed_conversations_passed", 0) >= 2,
        "no_response_zero": summary.get("no_response_cases", 0) == 0,
        "zero_baseline_regressions": (not regressions
                                      and not dimension_regressions),
    }
    return {
        "schema": "qwen_panel_regression_report.v1",
        "baseline_report": str(baseline_path),
        "baseline_sha256": _sha(baseline_path),
        "new_report": str(new_path),
        "new_sha256": _sha(new_path),
        "new_evaluator_revision": new.get("evaluator_revision"),
        "baseline_summary": old.get("summary"),
        "new_summary": summary,
        "targets": targets,
        "passed": all(targets.values()),
        "matched_rows": len(matched),
        "preserved_passing_rows": len(preserved),
        "regressions": regressions,
        "dimension_regressions": dimension_regressions,
        "newly_fixed_rows": fixed,
        "remaining_failures": new_failures,
        "unmatched_new_rows": unmatched_new,
        "baseline_passed_rows": len(old_passed_keys),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.new, args.baseline)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": result["passed"], "summary": result["new_summary"],
                      "regressions": len(result["regressions"]),
                      "targets": result["targets"]}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
