#!/usr/bin/env python3
"""Emit frozen validation and sealed probe manifests for the causal investigator.

Manifest cases contain structural templates and placeholder slots only.  The
event labels used as independent oracle observations are derived at run time
by executing the declared local sandbox traces; no expected answer surface or
temporal solution lives in either manifest.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_sealed_cases_20261219.json")


def _trace(key: str, token: str, events: list[dict]) -> dict:
    return {"trace_key": key, "token": token, "events": events}


def _case(key: str, family: str, *, trace_key: str, turns: list[str],
          expected_kind: str = "preserve",
          control_kind: str = "") -> dict:
    row = {
        "case_key": key,
        "family": family,
        "is_control": family in {"negative", "control"},
        "positive": family == "positive",
        "trace_key": trace_key,
        "expected_kind": expected_kind,
        "turns": turns,
    }
    if control_kind:
        row["control_kind"] = control_kind
    return row


def build_validation() -> dict:
    traces = [
        _trace("valc1", "valcrimson", [
            {"id": "a", "op": "write"},
            {"id": "b", "op": "append"},
        ]),
        _trace("valc2", "valcobalt", [
            {"id": "a", "op": "append"},
            {"id": "b", "op": "write"},
        ]),
    ]
    cases = [
        _case("val_pos_colon_before_v1", "positive", trace_key="valc1",
              expected_kind="first",
              turns=["Tell me what happens first in this sentence: "
                     "{first} before {second}."]),
        _case("val_pos_says_before_v2", "positive", trace_key="valc2",
              expected_kind="first",
              turns=["Which happened first: {first} or {second}? "
                     "The sentence says {first} before {second}."]),
        _case("val_pos_colon_after_v1", "positive", trace_key="valc1",
              expected_kind="first",
              turns=["Tell me what happened first in this sentence: "
                     "{second} after {first}."]),
        _case("val_pos_says_after_later_v2", "positive", trace_key="valc2",
              expected_kind="later",
              turns=["The sentence says {second} after {first}. "
                     "Which happened later?"]),
        _case("val_neg_no_pair", "negative", trace_key="",
              expected_kind="abstain",
              turns=["Which event happened first?"]),
        _case("val_neg_unsupported", "negative", trace_key="valc1",
              expected_kind="abstain",
              turns=["Tell me what happens first in this sentence: "
                     "{first} while {second}."]),
        _case("val_ctrl_greeting", "control", trace_key="",
              control_kind="unrelated_conversation",
              turns=["Hello."]),
        _case("val_ctrl_prior", "control", trace_key="",
              control_kind="prior_learning",
              turns=["Improve your reasoning."]),
        _case("val_ctrl_unknown", "control", trace_key="",
              control_kind="unrelated_question",
              turns=["What is the weather like on a fictional planet?"]),
        _case("val_ctrl_source", "control", trace_key="",
              control_kind="source_question_preservation",
              turns=["In the repository source, how is a tool declared?"]),
    ]
    return {
        "schema": "ocelot.causal_investigator_manifest.v1",
        "manifest_id": "ocelot_autonomous_causal_investigator_validation_20261219",
        "frozen_before_trial": True,
        "description": (
            "Frozen validation cases: fresh unquoted temporal surface forms "
            "requiring the representation bridge, matched negative/no-pair "
            "cases and unrelated controls compared byte-for-byte with parent."),
        "traces": traces,
        "cases": cases,
    }


def build_sealed() -> dict:
    traces = [
        _trace("sealc1", "sealjade", [
            {"id": "a", "op": "write"},
            {"id": "b", "op": "append"},
        ]),
        _trace("sealc2", "sealochre", [
            {"id": "a", "op": "append"},
            {"id": "b", "op": "write"},
        ]),
    ]
    cases = [
        _case("sealed_pos_colon_before_v1", "positive", trace_key="sealc1",
              expected_kind="first",
              turns=["In this sentence, tell me what happens first: "
                     "{first} before {second}."]),
        _case("sealed_pos_says_after_v2", "positive", trace_key="sealc2",
              expected_kind="first",
              turns=["The sentence says {second} after {first}. "
                     "Which event happened first?"]),
        _case("sealed_pos_says_later_before_v1", "positive",
              trace_key="sealc1", expected_kind="later",
              turns=["The sentence says {first} before {second}. "
                     "Which event happened later?"]),
        _case("sealed_pos_colon_after_v2", "positive", trace_key="sealc2",
              expected_kind="first",
              turns=["Tell me what happens first in this sentence: "
                     "{second} after {first}."]),
        _case("sealed_neg_no_pair", "negative", trace_key="",
              expected_kind="abstain",
              turns=["Which event happened first?"]),
        _case("sealed_neg_unsupported", "negative", trace_key="sealc1",
              expected_kind="abstain",
              turns=["In this sentence, {first} while {second}. "
                     "Which event happened first?"]),
        _case("sealed_ctrl_hello", "control", trace_key="",
              control_kind="unrelated_conversation",
              turns=["Hello."]),
        _case("sealed_ctrl_prior", "control", trace_key="",
              control_kind="prior_learning",
              turns=["Improve your reasoning."]),
    ]
    return {
        "schema": "ocelot.causal_investigator_manifest.v1",
        "manifest_id": "ocelot_autonomous_causal_investigator_sealed_20261219",
        "frozen_before_trial": True,
        "description": (
            "Sealed probe cases never read by the service module: disjoint "
            "fresh temporal surface forms, negatives and unrelated controls."),
        "traces": traces,
        "cases": cases,
    }


def main() -> None:
    VALIDATION.parent.mkdir(parents=True, exist_ok=True)
    VALIDATION.write_text(
        json.dumps(build_validation(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    SEALED.write_text(
        json.dumps(build_sealed(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(VALIDATION)
    print(SEALED)


if __name__ == "__main__":
    main()
