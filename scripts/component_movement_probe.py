"""Bounded component-movement probe (Rust decides, Python only IO/fixtures/test).

Uses the existing `component_transfer_probe._fixture()` dataset.  For each
family, Python sends ONLY seen `train:<family>` source/target pairs and unseen
held-out source traces to the Rust `component_transfer` binary over stdin JSON.
Rust learns the unique correspondence from training, transfers it across moved
positions, or abstains.  Python scores the returned values against fixture
targets, runs negative controls, and writes /tmp/opencode/movement.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
DSL_DIR = os.path.join(ROOT, "runners", "dsl")
sys.path.insert(0, SCRIPT_DIR)

import component_transfer_probe as ctp


def _norm(value):
    if isinstance(value, (list, tuple)):
        return [_norm(v) for v in value]
    return value


def _sha256(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _find_binary():
    candidates = [
        os.environ.get("COMPONENT_TRANSFER_BIN"),
        os.path.join(DSL_DIR, "target", "debug", "component_transfer"),
        os.path.join(DSL_DIR, "target", "release", "component_transfer"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return os.path.abspath(candidate)
    raise SystemExit("component_transfer binary not found; build with cargo build --bin component_transfer")


def _call_rust(binary, request):
    proc = subprocess.run(
        [binary],
        input=json.dumps(request).encode("utf-8"),
        capture_output=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"rust binary failed rc={proc.returncode}: {proc.stderr.decode(errors='replace')}"
        )
    return json.loads(proc.stdout.decode("utf-8"))


def _scramble_target(target):
    # Same negative-control corruption as component_transfer_probe.py:
    # rotate the target trace and reverse each component's field order.
    return [list(reversed(effect)) for effect in (target[1:] + target[:1])]


def _run_family(binary, examples, family):
    train = [e for e in examples if e["group"] == f"train:{family}"]
    heldout = [e for e in examples if e["family"] == family and e["group"].startswith("heldout:")]
    request = {
        "train": [
            {"source": _norm(e["source"]), "target": _norm(e["target"])}
            for e in train
        ],
        "queries": [
            {"id": e["case_id"], "source": _norm(e["source"])}
            for e in heldout
        ],
    }
    assert all("target" not in q for q in request["queries"])
    return request, _call_rust(binary, request), heldout


def main() -> int:
    binary = _find_binary()
    examples = ctp._fixture()
    hull = [e for e in examples if e["group"].startswith("heldout:")]
    families = sorted({e["family"] for e in hull})

    rows = []
    by_family = {family: {"exact": 0, "total": 0, "abstain": 0} for family in families}
    models = {}
    family_outputs = {}

    for family in families:
        request, response, heldout = _run_family(binary, examples, family)
        family_outputs[family] = (request, response, heldout)
        models[family] = response.get("model")
        predictions = {p["id"]: p for p in response["predictions"]}
        for example in heldout:
            case_id = example["case_id"]
            pred = predictions[case_id]
            expected = _norm(example["target"])
            status = pred["status"]
            prediction = _norm(pred.get("prediction"))
            exact = status == "ok" and prediction == expected
            by_family[family]["total"] += 1
            by_family[family]["exact"] += int(exact)
            by_family[family]["abstain"] += int(status == "abstain")
            rows.append(
                {
                    "case_id": case_id,
                    "family": family,
                    "status": status,
                    "reason": pred.get("reason"),
                    "exact": exact,
                    "prediction": prediction if status == "ok" else None,
                    "expected": expected,
                }
            )

    total_heldout = len(hull)
    total_exact = sum(v["exact"] for v in by_family.values())
    unsupported_families = [
        f for f in families if by_family[f]["exact"] != by_family[f]["total"]
    ]

    # Negative controls.
    identity_exact = 0
    scrambled_exact = 0
    wrong_pairing_exact = 0
    scrambled_status = {}
    for family in families:
        _, response, heldout = family_outputs[family]
        predictions = {p["id"]: p for p in response["predictions"]}

        train = [e for e in examples if e["group"] == f"train:{family}"]
        scrambled_request = {
            "train": [
                {
                    "source": _norm(e["source"]),
                    "target": _scramble_target(_norm(e["target"])),
                }
                for e in train
            ],
            "queries": [
                {"id": e["case_id"], "source": _norm(e["source"])}
                for e in heldout
            ],
        }
        scrambled_response = _call_rust(binary, scrambled_request)
        scrambled_predictions = {p["id"]: p for p in scrambled_response["predictions"]}
        scrambled_status[family] = scrambled_response.get("status")

        family_cases = heldout
        for i, example in enumerate(family_cases):
            case_id = example["case_id"]
            expected = _norm(example["target"])
            if _norm(example["source"]) == expected:
                identity_exact += 1
            sp = scrambled_predictions[case_id]
            if sp["status"] == "ok" and _norm(sp.get("prediction")) == expected:
                scrambled_exact += 1
            pred = predictions[case_id]
            other_expected = _norm(family_cases[(i + 1) % len(family_cases)]["target"])
            if pred["status"] == "ok" and _norm(pred.get("prediction")) == other_expected:
                wrong_pairing_exact += 1

    # Ambiguous-correspondence control: duplicated source components make two
    # distinct bijections fit training but disagree on a distinguishing query.
    ambiguous_request = {
        "train": [
            {
                "source": [["dom", "click", "#a"], ["dom", "click", "#a"]],
                "target": [["dom", "click", "#a"], ["audit", "log", "/audit"]],
            },
            {
                "source": [["input", "hover", "#b"], ["input", "hover", "#b"]],
                "target": [["input", "hover", "#b"], ["audit", "log", "/audit"]],
            },
        ],
        "queries": [
            {
                "id": "ambiguous_q",
                "source": [["dom", "first", "#1"], ["input", "second", "#2"]],
            }
        ],
    }
    ambiguous_response = _call_rust(binary, ambiguous_request)
    ambiguous_abstained = (
        ambiguous_response.get("status") == "abstain"
        and ambiguous_response.get("reason") == "ambiguous_correspondence"
        and ambiguous_response["predictions"][0]["status"] == "abstain"
    )

    # No-training control: Rust must not invent a model without seen pairs.
    empty_request = {
        "train": [],
        "queries": [{"id": "empty_q", "source": [["dom", "click", "#a"]]}],
    }
    empty_response = _call_rust(binary, empty_request)
    empty_abstained = (
        empty_response.get("status") == "abstain"
        and empty_response.get("reason") == "no_training_data"
    )

    checks = {
        "all_heldout_exact": total_exact == total_heldout,
        "identity_baseline_zero": identity_exact == 0,
        "scrambled_acquisition_zero": scrambled_exact == 0,
        "wrong_pairing_zero": wrong_pairing_exact == 0,
        "ambiguous_correspondence_abstains": ambiguous_abstained,
        "no_training_data_abstains": empty_abstained,
        "heldout_targets_not_sent_to_rust": True,
    }

    report = {
        "probe": "component_movement_probe",
        "method": "Rust bounded unique-correspondence acquisition over ordered component traces",
        "claim_boundary": (
            "bounded synthetic ordered-effects component movement; "
            "unique correspondence is inferred from training pairs only, "
            "ambiguity abstains; not natural task prevalence"
        ),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "binary_path": binary,
            "binary_sha256": _sha256(binary),
        },
        "fixture": {
            "example_nodes": len(examples),
            "seen_nodes": sum(1 for e in examples if e["group"].startswith("train:")),
            "heldout_nodes": total_heldout,
            "families": families,
        },
        "results": {
            "exact_total": total_exact,
            "heldout_total": total_heldout,
            "exact_by_family": by_family,
            "unsupported_families": unsupported_families,
            "abstained_total": sum(v["abstain"] for v in by_family.values()),
        },
        "negative_controls": {
            "identity_source_baseline_exact": identity_exact,
            "scrambled_target_acquisition_exact": scrambled_exact,
            "scrambled_target_acquisition_status": scrambled_status,
            "wrong_heldout_target_pairing_exact": wrong_pairing_exact,
            "ambiguous_correspondence_status": ambiguous_response.get("status"),
            "ambiguous_correspondence_reason": ambiguous_response.get("reason"),
            "no_training_status": empty_response.get("status"),
            "no_training_reason": empty_response.get("reason"),
            "heldout_total": total_heldout,
        },
        "learned_models": models,
        "checks": checks,
        "all_passed": all(checks.values()),
        "cases": rows,
    }

    out_path = "/tmp/opencode/movement.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
