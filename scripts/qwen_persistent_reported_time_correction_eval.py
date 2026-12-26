#!/usr/bin/env python3
"""Qwen-free held-out time change using the acquired report/correction path."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
_CORRECTION_EVAL_PATH = ROOT / "scripts/qwen_persistent_reported_scope_correction_eval.py"
_CORRECTION_EVAL_SPEC = importlib.util.spec_from_file_location(
    "_qwen_time_case_reported_correction_eval", _CORRECTION_EVAL_PATH)
if _CORRECTION_EVAL_SPEC is None or _CORRECTION_EVAL_SPEC.loader is None:
    raise RuntimeError("could not load isolated correction evaluator")
correction = importlib.util.module_from_spec(_CORRECTION_EVAL_SPEC)
_CORRECTION_EVAL_SPEC.loader.exec_module(correction)

FIRST = "Nora thinks the ferry is running, but says we should depart before seven."
INTERRUPTION = "The paintbrushes are stored in the shed."
OLD = "we should depart before seven"
NEW = "we should depart after seven"
FIX = (f'Actually, when I said "{OLD}", I meant "{NEW}".')


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    # Reuse the tested ordinary conversation, reload and scoring path with a
    # frozen new time/value pair and new surface content.
    correction.FIRST = FIRST
    correction.INTERRUPTION = INTERRUPTION
    correction.OLD_TEXT = OLD
    correction.NEW_TEXT = NEW
    correction.CORRECTION = FIX
    correction.REPORTER_CHANGE_CORRECTION = FIX
    correction.REPORT_QUERY = f"Who reported that {OLD}?"
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-reported-time-correction-") as tmp:
        scratch = Path(tmp)
        arms = [
            correction._run_arm("time_trained", correction.TRAINED, None, scratch,
                                correction_text=FIX),
            correction._run_arm("time_no_teaching", correction.BASE, None, scratch,
                                correction_text=FIX),
            correction._run_arm("time_withdrawn", correction.TRAINED, "withdraw", scratch,
                                correction_text=FIX),
            correction._run_arm("time_restored", correction.TRAINED, "restore", scratch,
                                correction_text=FIX),
            correction._run_arm("time_transcript_only", correction.TRAINED,
                                 "transcript_only", scratch, correction_text=FIX),
        ]
        wrong_speaker = correction._run_unresolved_correction(
            "time_wrong_speaker", ambiguous=False, scratch=scratch)
    report = {
        "schema": "qwen_persistent_reported_time_correction.v1",
        "status": "completed", "qwen_connected": False,
        "case": {"turns": [FIRST, INTERRUPTION, FIX], "old": OLD, "new": NEW},
        "case_sha256": hashlib.sha256("\n".join((FIRST, INTERRUPTION, FIX)).encode()).hexdigest(),
        "wall_seconds": round(time.monotonic() - started, 3),
        "arms": arms, "wrong_speaker_control": wrong_speaker,
        "score": {"passed": sum(bool(x["passed"]) for x in arms)
                            + int(bool(wrong_speaker["passed"])), "total": len(arms) + 1},
        "interpretation": (
            "This held-out case tests a changed temporal value in an acquired reported-speech "
            "construction after interruption and full save/reload, with Qwen disabled. "
            "The base, withdrawal, transcript-only and wrong-speaker arms are controls. "
            "It does not establish general temporal reasoning or broad dialogue competence."),
        "rerun": "PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_reported_time_correction_eval.py --output /tmp/qwen-reported-time-correction.json",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "score": report["score"],
                      "wall_seconds": report["wall_seconds"]}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output)
