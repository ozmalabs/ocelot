"""Repeat the same revealed/withheld split on two local Ocelot checkouts.

Run once per checkout in a fresh process. The trusted synthetic fixtures
exercise ProgEval and the Python renderer. For MBPP we evaluate graph IR
only. The shipped training exemplars are available. The test split is
reported separately and no reference source is supplied in a request.
"""
from __future__ import annotations

import argparse
from collections import Counter
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys


FIXTURES = {
    "synthetic": ("prog_synthesis_battery/tasks.json",
                  "e2e4aa2a1e1cf92779e144cd4011c701dfba63b9c8550404a340250ecc5af72e"),
    "mbpp": ("mbpp/sanitized-mbpp.json",
             "ca95deaa9a01ef0a6f439f88bcf0dd3db3563d22f22aad6cae04ebb9a8d8c8e9"),
}


def fixture(root, key):
    name, sha = FIXTURES[key]
    raw = (root / "tests" / "fixtures" / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"Unexpected fixture contents for {name}")
    return json.loads(raw)


def import_helper(name, globals=None, locals=None, fromlist=(), level=0):
    """Only the two named standard library helpers emitted by the renderer."""
    if not level:
        if name == "math" and fromlist == ("prod",):
            return math
        if name == "functools" and fromlist == ("reduce",):
            return functools
    raise ImportError(name)


def python_check(sub, result, rows):
    """Execute only generated functions from the pinned synthetic fixture.

    This protocol differs from the historical battery's empty builtins.
    It supplies eight named builtins and two standard library helpers.
    Use trusted local code only.
    """
    from domains import render_python
    from scripts.prog_synthesis_battery import agree

    render_python.install_python_statement_renderer(sub)
    output = render_python.render_program(sub, result["program"])
    if not output["ok"]:
        return "render_gap"
    allowed = {f.__name__: f for f in (abs, enumerate, int, len, min, max, range, sum)}
    scope = {"__builtins__": {**allowed, "__import__": import_helper}}
    try:
        exec(output["source"], scope)
        fn = scope[output["name"]]
        for row in rows:
            if not agree(fn(**row["inputs"]), row["expected"]):
                return "disagrees"
    except Exception as exc:
        return f"error:{type(exc).__name__}"
    return "passed"


def solve(prompt, revealed, withheld, *, synthetic, diagnostics=None):
    from domains import prog_synthesis
    from scripts import mbpp_arc3_battery, prog_synthesis_battery

    sub, agent = prog_synthesis_battery.boot(False)
    result = prog_synthesis.synthesize_from_request(sub, agent, prompt, revealed)
    status = result.get("status")
    if diagnostics is not None:
        diagnostics["whole_goal_candidates"] = result.get("enumerate", {}).get("tested")
        if status == "accepted" and "probe" in diagnostics:
            diagnostics["probe_result"] = prog_synthesis_battery.holdout_verdict(
                result["ir"], [diagnostics["probe"]])["rows"][0]
    if status != "accepted":
        return status or "unrecognized", "unmeasured"
    evaluator = prog_synthesis_battery if synthetic else mbpp_arc3_battery
    checks = evaluator.holdout_verdict(result["ir"], withheld)
    if not checks["all_ok"]:
        return "disagrees", "unmeasured"
    python = (python_check(sub, result, revealed + withheld)
              if synthetic else "unmeasured")
    return "passed", python


def run(root):
    os.environ.update(OZMA_NO_LLM="1", OZMA_SEED_PERSIST_DISABLED="1")
    os.chdir(root)
    sys.path[:0] = [str(root), str(root / "runners/dsl/python")]
    from domains.engine_provenance import engine_preamble, rust_source_fingerprint
    engine_preamble(str(root))
    from domains import mbpp_spec

    # Post-hoc probes for coincidental fits. They never enter the problem,
    # the search or the published fixed-fixture denominators.
    witnesses = {
        "la_13_first_item": {"inputs": {"items": [5, 1, 2]}, "expected": 5},
        "la_25_index_of_max": {"inputs": {"items": [9, 1, 3]}, "expected": 0},
    }
    synthetic, diagnostics = {}, {}
    for task in fixture(root, "synthetic")["tasks"]:
        detail = diagnostics[task["id"]] = {}
        if task["id"] in witnesses:
            detail["probe"] = witnesses[task["id"]]
        synthetic[task["id"]] = solve(
            task["request_text"], task["example_rows"], task["held_out_rows"],
            synthetic=True, diagnostics=detail,
        )
    from scripts.mbpp_zero_shot_baseline import split_tasks
    from scripts.prog_synthesis_battery import boot

    tasks = [{k: row[k] for k in ("task_id", "prompt", "test_list")}
             for row in fixture(root, "mbpp")]
    splits = {name: sorted(str(t["task_id"]) for t in group)
              for name, group in split_tasks(tasks).items()}
    sample, _ = boot(False)
    exemplars = {str(int(sample.node(n)["attrs"]["task_id"])) for n in sample.nodes("Exemplar")}
    if not exemplars.issubset(splits["train"]):
        raise ValueError("Found an exemplar outside the training split")
    mbpp = {}
    for task in tasks:
        tid = str(task["task_id"])
        parsed = mbpp_spec.parse_asserts({"test_list": task["test_list"]})
        split = mbpp_spec.split_rows(parsed["rows"], "primary")
        if not split["runnable"]:
            mbpp[tid] = "excluded"
            continue
        try:
            mbpp[tid], _ = solve(
                task["prompt"], split["revealed"], split["held_out"], synthetic=False
            )
        except (ValueError, TypeError, OverflowError) as exc:
            # Keep incompatible values and adapter failures in the denominator.
            print(f"MBPP {tid}: {type(exc).__name__}: {exc}", file=sys.stderr)
            mbpp[tid] = ("unsupported_complex" if "cannot convert Python complex" in str(exc)
                         else f"error:{type(exc).__name__}")
    return {
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "engine_source": rust_source_fingerprint(str(root)),
        "fixtures": {key: sha for key, (_, sha) in FIXTURES.items()},
        "protocol": "ocelot.synthesis.paired.v2",
        "evaluator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "mbpp_splits": splits,
        "training_exemplars": sorted(exemplars),
        "synthetic_diagnostics": diagnostics,
        "program": {key: value[0] for key, value in synthetic.items()},
        "python": {key: value[1] for key, value in synthetic.items()},
        "mbpp": mbpp,
    }


def compare(before, after):
    for field in ("protocol", "evaluator_sha256", "fixtures", "mbpp_splits", "training_exemplars"):
        if before[field] != after[field]:
            raise ValueError(f"Different {field}")
    summary = {}
    groups = {name: (before[name], after[name]) for name in ("program", "python", "mbpp")}
    for name, ids in before["mbpp_splits"].items():
        groups["mbpp_" + name] = ({k: before["mbpp"][k] for k in ids},
                                  {k: after["mbpp"][k] for k in ids})
    for group, (old, new) in groups.items():
        if old.keys() != new.keys():
            raise ValueError(f"Different task IDs for {group}")
        prior = {key for key in old if old[key] == "passed"}
        current = {key for key in new if new[key] == "passed"}
        summary[group] = {
            "before": dict(Counter(old.values())),
            "after": dict(Counter(new.values())),
            "preserved": len(prior & current),
            "gained": sorted(current - prior),
            "lost": sorted(prior - current),
        }
    return {"before": before, "after": after, "summary": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--before", type=Path, help="Result of an earlier single run")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = args.report.resolve()
    before = json.loads(args.before.read_bytes()) if args.before else None
    result = run(args.root.resolve())
    if before is not None:
        result = compare(before, result)
        print(json.dumps(result["summary"], indent=2))
    report.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
