"""Post-hoc checks for three collection reductions in the MBPP fixture.

Run once per trusted checkout, in a fresh interpreter. The witness rows
test the returned program only. Never add them to a synthesis request.
"""
from __future__ import annotations

import argparse
import hashlib
from itertools import product
import json
import math
import os
from pathlib import Path
import subprocess
import sys

if __package__:
    from . import synthesis
else:
    import synthesis


def witnesses(task_id, parameter):
    domain = range(-2, 3)
    if task_id in (120, 409):
        for a, b, c, d in product(domain, repeat=4):
            products = (a * b, c * d)
            expected = max(map(abs, products)) if task_id == 120 else min(products)
            yield {"inputs": {parameter: [(a, b), (c, d)]}, "expected": expected}
    elif task_id == 573:
        for length in range(5):
            for xs in product(domain, repeat=length):
                yield {"inputs": {parameter: list(xs)}, "expected": math.prod(set(xs))}
    else:
        raise ValueError(task_id)


def run(root):
    os.environ.update(OZMA_NO_LLM="1", OZMA_SEED_PERSIST_DISABLED="1")
    os.chdir(root)
    sys.path[:0] = [str(root), str(root / "runners/dsl/python")]
    from domains.engine_provenance import engine_preamble, rust_source_fingerprint
    engine_preamble(str(root))
    from domains import mbpp_spec, prog_synthesis
    from scripts import mbpp_arc3_battery, prog_synthesis_battery

    tasks = {t["task_id"]: t for t in synthesis.fixture(root, "mbpp")}
    results = {}
    for task_id in (120, 409, 573):
        task = tasks[task_id]
        parsed = mbpp_spec.parse_asserts({"test_list": task["test_list"]})
        split = mbpp_spec.split_rows(parsed["rows"], "primary")
        sub, agent = prog_synthesis_battery.boot(False)
        result = prog_synthesis.synthesize_from_request(
            sub, agent, task["prompt"], split["revealed"])
        parameter, = split["revealed"][0]["inputs"]
        rows = list(witnesses(task_id, parameter))
        record = results[str(task_id)] = {
            "status": result["status"], "gap": result["gap_reason"],
            "witnesses": len(rows),
            "witness_sha256": hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
            "native_passes": None, "python_all": "unmeasured", "held_out_passed": None,
        }
        if result["status"] == "accepted":
            checked = mbpp_arc3_battery.holdout_verdict(result["ir"], rows)
            record.update(
                held_out_passed=mbpp_arc3_battery.holdout_verdict(
                    result["ir"], split["held_out"])["all_ok"],
                native_passes=checked["n_ok"],
                first_disagreement=next((r for r in checked["rows"] if not r["ok"]), None),
                python_all=synthesis.python_check(sub, result, rows),
            )
    return {
        "protocol": "ocelot.collection_witnesses.v1",
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "engine_source": rust_source_fingerprint(str(root)),
        "fixture_sha256": synthesis.FIXTURES["mbpp"][1],
        "evaluator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "helper_sha256": hashlib.sha256(Path(synthesis.__file__).read_bytes()).hexdigest(),
        "tasks": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = args.report.resolve()
    data = run(args.root.resolve())
    report.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
