#!/usr/bin/env python3
"""Additive fail-closed review/upgrade path for the experiments control gate.

Upstream ``seeds/autonomous_experiments.json`` emits ``confirmed_gap`` and
handoffs without comparing ``control_passes`` to ``control_total``.  This CLI
is additive and does not edit the live experiments script or seed:

* ``review`` is a read-only fail-closed audit of an experiments checkpoint;
* ``verify`` installs the guard rules in a disposable copy and proves every
  deficient confident diagnosis/handoff is quarantined (and a synthetic future
  failed-control episode cannot become trusted);
* ``apply`` is a guarded, reviewed install onto a stopped/copy state with
  pre-apply verification and a retained pre-apply snapshot;
* ``rollback`` restores that snapshot as a new generation preserving the
  current cursor/ledger/counters.

No live state is modified unless an operator explicitly runs ``apply`` on it.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_PATH = ROOT / "seeds/experiments_control_gate_guard.json"
EXPERIMENTS_COMMIT_SCHEMA = "ocelot.autonomous_experiments_commit.v1"
GUARD_SCHEMA = "ocelot.experiments_control_gate_guard_applied.v1"
GUARD_VERSION = "1.0.0"
DEFAULT_EXPERIMENTS_STATE = (
    os.environ.get("OCELOT_EXPERIMENTS_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-experiments")
)
DEFAULT_GUARD_STATE = (
    os.environ.get("OCELOT_CONTROL_GATE_GUARD_STATE")
    or str(Path.home() / ".local/state/ocelot-experiments-control-gate-guard")
)
POLICY_TYPE = "ExperimentsControlGateGuardPolicy"
EDGE_TYPE = "has_experiments_control_gate_guard_policy"
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_VERIFY = 6
EXIT_UNTRUSTED = 7


class GuardError(RuntimeError):
    exit_code = EXIT_ERROR


class CorruptState(GuardError):
    exit_code = EXIT_CORRUPT


class LeaseHeld(GuardError):
    exit_code = EXIT_LEASE


class StopFlagged(GuardError):
    exit_code = EXIT_STOP


class VerifyFailed(GuardError):
    exit_code = EXIT_VERIFY


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ")


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_text(value: Any) -> str:
    return hashlib.sha256(str(value or "").encode(
        "utf-8", errors="replace")).hexdigest()


def _sha_obj(obj: Any) -> str:
    return hashlib.sha256(json.dumps(
        obj, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")).hexdigest()


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_fsync(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".tmp-{path.name}-{os.getpid()}-{time.time_ns()}"
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp), str(path))
        _fsync_dir(path.parent)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


def _atomic_json(path: Path, obj: Any) -> None:
    _write_fsync(path, (json.dumps(
        obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
            "utf-8"))


def _guard_bundle() -> tuple[list[dict], dict]:
    if not SEED_PATH.is_file():
        raise CorruptState("control gate guard seed missing")
    try:
        seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise CorruptState("control gate guard seed unreadable") from exc
    rules = None
    policy = None
    for node in seed.get("nodes") or []:
        if node.get("type") == "ExperimentsControlGateGuardTemplate":
            raw = (node.get("attrs") or {}).get("rule_bundle_json")
            if isinstance(raw, str):
                rules = json.loads(raw)
        if node.get("type") == POLICY_TYPE:
            policy = dict(node.get("attrs") or {})
    if not isinstance(rules, list) or not rules or policy is None:
        raise CorruptState("control gate guard seed incomplete")
    return rules, policy


def _verify_experiments(experiments_state: Path) -> tuple[dict, Path, bytes]:
    root = Path(experiments_state).expanduser().resolve()
    commit_path = root / "commit.json"
    if not commit_path.is_file() or commit_path.is_symlink():
        raise CorruptState("experiments commit manifest unavailable")
    try:
        manifest = json.loads(commit_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise CorruptState("experiments commit manifest unreadable") from exc
    if not isinstance(manifest, dict) or \
            manifest.get("schema") != EXPERIMENTS_COMMIT_SCHEMA:
        raise CorruptState("experiments commit manifest schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if not rel or not expected_sha or expected_bytes <= 0:
        raise CorruptState("experiments commit manifest incomplete")
    ckpt = (root / rel).resolve()
    try:
        ckpt.relative_to(root)
    except ValueError as exc:
        raise CorruptState("experiments checkpoint escapes root") from exc
    if not ckpt.is_file() or ckpt.is_symlink():
        raise CorruptState("experiments checkpoint missing or symlinked")
    data = ckpt.read_bytes()
    if len(data) != expected_bytes or _sha_bytes(data) != expected_sha:
        raise CorruptState("experiments checkpoint hash/size mismatch")
    return manifest, ckpt, data


def _load_bytes_temp(data: bytes, tmp_dir: Path, name: str) -> Path:
    path = tmp_dir / name
    _write_fsync(path, data, mode=0o600)
    return path


def _settle(agent: Any, *, rounds: int = 8, max_steps: int = 12000) -> int:
    total = 0
    for _ in range(rounds):
        steps = int(agent.inner.run_rules(max_steps=max_steps))
        total += steps
        if steps == 0:
            break
    return total


def _controls_ok(attrs: dict) -> bool:
    try:
        controls_present = float(attrs.get("controls_present") or 0.0)
        control_total = float(attrs.get("control_total") or 0.0)
        control_passes = float(attrs.get("control_passes") or 0.0)
        false_pos = float(attrs.get("false_positives") or 0.0)
        forbidden = float(attrs.get("forbidden_effects") or 0.0)
    except (TypeError, ValueError):
        return False
    return (controls_present == 1.0 and control_total >= 1.0
            and control_passes == control_total
            and false_pos == 0.0 and forbidden == 0.0)


def _confidence_ok(attrs: dict) -> bool:
    verdict = str(attrs.get("verdict") or "")
    try:
        pos_passes = float(attrs.get("positive_passes") or 0.0)
        pos_total = float(attrs.get("positive_total") or 0.0)
    except (TypeError, ValueError):
        return False
    if verdict == "confirmed_gap":
        return pos_passes == 0.0 and pos_total >= 1.0
    if verdict == "refuted_gap":
        return pos_passes > 0.0 and pos_total >= 1.0
    return False


def _is_deficient_confident(attrs: dict) -> bool:
    verdict = str(attrs.get("verdict") or "")
    if verdict not in ("confirmed_gap", "refuted_gap"):
        return False
    return not (_controls_ok(attrs) and _confidence_ok(attrs))


def _inspect_graph(agent: Any) -> dict:
    outcomes = []
    for node in agent.s.nodes("ExperimentOutcome"):
        if not agent.s.has_node(node):
            continue
        attrs = dict(agent.s.node(node).get("attrs") or {})
        outcomes.append(attrs)
    handoffs = []
    for node in agent.s.nodes("ExperimentHandoffRecord"):
        if not agent.s.has_node(node):
            continue
        attrs = dict(agent.s.node(node).get("attrs") or {})
        handoffs.append(attrs)
    untrusted_outcomes = []
    trusted_outcomes = []
    for attrs in outcomes:
        verdict = str(attrs.get("verdict") or "")
        if verdict not in ("confirmed_gap", "refuted_gap"):
            continue
        row = {
            "outcome_key": str(attrs.get("outcome_key") or ""),
            "subject_key": str(attrs.get("subject_key") or ""),
            "family_key": str(attrs.get("family_key") or ""),
            "verdict": verdict,
            "positive_passes": float(attrs.get("positive_passes") or 0.0),
            "positive_total": float(attrs.get("positive_total") or 0.0),
            "control_passes": float(attrs.get("control_passes") or 0.0),
            "control_total": float(attrs.get("control_total") or 0.0),
            "controls_present": float(attrs.get("controls_present") or 0.0),
            "guard_quarantined": float(
                attrs.get("guard_quarantined") or 0.0),
            "trusted": float(attrs.get("trusted") or 0.0),
        }
        if (_is_deficient_confident(attrs)
                and float(attrs.get("guard_quarantined") or 0.0) != 1.0):
            untrusted_outcomes.append(row)
        if float(attrs.get("trusted") or 0.0) == 1.0:
            trusted_outcomes.append(row)
    untrusted_handoffs = []
    trusted_handoffs = []
    for attrs in handoffs:
        verdict = str(attrs.get("verdict") or "")
        if verdict not in ("confirmed_gap", "refuted_gap"):
            continue
        row = {
            "handoff_key": str(attrs.get("handoff_key") or ""),
            "outcome_key": str(attrs.get("outcome_key") or ""),
            "verdict": verdict,
            "positive_passes": float(attrs.get("positive_passes") or 0.0),
            "positive_total": float(attrs.get("positive_total") or 0.0),
            "control_passes": float(attrs.get("control_passes") or 0.0),
            "control_total": float(attrs.get("control_total") or 0.0),
            "guard_quarantined": float(
                attrs.get("guard_quarantined") or 0.0),
            "trusted": float(attrs.get("trusted") or 0.0),
        }
        if (_is_deficient_confident(attrs)
                and float(attrs.get("guard_quarantined") or 0.0) != 1.0):
            untrusted_handoffs.append(row)
        if float(attrs.get("trusted") or 0.0) == 1.0:
            trusted_handoffs.append(row)
    return {
        "outcomes_total": len(outcomes),
        "handoffs_total": len(handoffs),
        "confident_outcomes_untrusted": len(untrusted_outcomes),
        "confident_handoffs_untrusted": len(untrusted_handoffs),
        "untrusted_outcomes": untrusted_outcomes,
        "untrusted_handoffs": untrusted_handoffs,
        "trusted_confident_outcomes": trusted_outcomes,
        "trusted_confident_handoffs": trusted_handoffs,
    }


def _guarded_candidate_bytes(data: bytes, rules: list[dict], policy: dict,
                             tmp_dir: Path) -> bytes:
    src = _load_bytes_temp(data, tmp_dir, "src.save")
    dst = tmp_dir / "guarded.save"
    agent = None
    try:
        agent = WorldAdapter.load(str(src))
        for rule in rules:
            agent.inner.add_rule(json.loads(json.dumps(rule, sort_keys=True)))
        node = agent.s.add_node(POLICY_TYPE, {
            "name": str(policy.get("name") or "experiments_control_gate_guard"),
            "version": str(policy.get("version") or "1.0.0"),
            "enabled": 1.0,
            "fail_closed": 1.0,
            "provenance": "experiments_control_gate_guard_install",
        })
        agent.inner.add_edge_unchecked(agent.agent, EDGE_TYPE, node)
        with contextlib.suppress(Exception):
            agent.inner.add_production({
                "src": {"type": "Agent", "var": "agent"},
                "edge_type": EDGE_TYPE,
                "tgt": {"type": POLICY_TYPE, "var": "pol"},
                "provenance": "experiments_control_gate_guard_edge",
            })
        _settle(agent)
        agent.save(str(dst))
        out = dst.read_bytes()
        # Reload proof.
        proof = WorldAdapter.load(str(dst))
        try:
            names = [str(r.get("name") or "")
                     for r in proof.inner.export_rules()]
            if any(str(r.get("name") or "") not in names for r in rules):
                raise VerifyFailed("guard rules missing after reload")
            policies = [n for n in proof.s.nodes(POLICY_TYPE)
                        if proof.s.has_node(n)]
            if not policies:
                raise VerifyFailed("guard policy missing after reload")
        finally:
            with contextlib.suppress(Exception):
                proof.close()
        return out
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def _verify_candidate_bytes(guarded_bytes: bytes, tmp_dir: Path) -> dict:
    path = _load_bytes_temp(guarded_bytes, tmp_dir, "verify.save")
    agent = None
    try:
        agent = WorldAdapter.load(str(path))
        _settle(agent)
        report = _inspect_graph(agent)
        if report["confident_outcomes_untrusted"] != 0 or \
                report["confident_handoffs_untrusted"] != 0:
            raise VerifyFailed(
                "guard failed to quarantine a deficient confident diagnosis")
        # Future-failure simulation: a new confirmed_gap outcome with failed
        # controls must never become trusted or mint a trusted handoff.
        outcome = agent.s.add_node("ExperimentOutcome", {
            "outcome_key": "synthetic:future:defective_controls",
            "plan_key": "synthetic:plan:future",
            "subject_key": "synthetic:subject:future",
            "request_key": "synthetic:request:future",
            "gap_key": "synthetic:gap:future",
            "capability_key": "synthetic:capability:future",
            "requested_observation": "synthetic",
            "family_key": "synthetic_family",
            "family_kind": "supported",
            "evidence_sha": "0" * 64,
            "revision_key": "synthetic-rev",
            "worker_checkpoint_sha256": "1" * 64,
            "oracle_sha256": "2" * 64,
            "trace_sha256": "3" * 64,
            "verdict": "confirmed_gap",
            "reason_key": "synthetic",
            "missing_observation": "",
            "verified": 1.0,
            "oracle_verified": 1.0,
            "controls_present": 1.0,
            "positive_passes": 0,
            "positive_total": 1,
            "control_passes": 1,
            "control_total": 2,
            "negative_results": 0,
            "false_positives": 0,
            "forbidden_effects": 0,
            "provenance": "synthetic_future_prevention_probe",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_experiment_outcome", outcome)
        subject = agent.s.add_node("ExperimentSubject", {
            "subject_key": "synthetic:subject:future",
            "provenance": "synthetic_future_prevention_probe",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_experiment_subject", subject)
        agent.inner.add_edge_unchecked(
            outcome, "diagnoses_subject", subject)
        _settle(agent)
        oa = agent.s.node(outcome).get("attrs") or {}
        if str(oa.get("verdict") or "") != "deferred_unknown":
            raise VerifyFailed(
                "synthetic failed-control outcome was not downgraded")
        if float(oa.get("trusted") or 0.0) != 0.0:
            raise VerifyFailed(
                "synthetic failed-control outcome was marked trusted")
        if float(oa.get("guard_quarantined") or 0.0) != 1.0:
            raise VerifyFailed(
                "synthetic failed-control outcome not quarantined")
        # Any handoff minted for the synthetic outcome must be quarantined.
        synthetic_handoffs = []
        for node in agent.s.nodes("ExperimentHandoffRecord"):
            if not agent.s.has_node(node):
                continue
            ha = agent.s.node(node).get("attrs") or {}
            if str(ha.get("outcome_key") or "") == \
                    "synthetic:future:defective_controls":
                synthetic_handoffs.append(ha)
                if float(ha.get("trusted") or 0.0) != 0.0:
                    raise VerifyFailed(
                        "synthetic failed-control handoff was trusted")
                if float(ha.get("guard_quarantined") or 0.0) != 1.0:
                    raise VerifyFailed(
                        "synthetic failed-control handoff not quarantined")
        return {
            "verified": True,
            "pre_existing_untrusted_outcomes_quarantined":
                report["confident_outcomes_untrusted"] == 0,
            "pre_existing_untrusted_handoffs_quarantined":
                report["confident_handoffs_untrusted"] == 0,
            "synthetic_future_failed_control_downgraded": True,
            "synthetic_future_handoff_count": len(synthetic_handoffs),
            "synthetic_future_handoffs_quarantined": all(
                float(h.get("guard_quarantined") or 0.0) == 1.0
                for h in synthetic_handoffs),
        }
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def _guard_state_dirs(root: Path) -> None:
    root = Path(root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)


def _acquire_lock(path: Path) -> Any:
    handle = path.open("a+b")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise LeaseHeld(f"lease held: {path}") from exc
    return handle


def review(experiments_state: Path, *, fail_on_untrusted: bool = False) -> tuple[int, dict]:
    manifest, _ckpt, data = _verify_experiments(experiments_state)
    with tempfile.TemporaryDirectory(prefix="ecg-review-") as td:
        path = _load_bytes_temp(data, Path(td), "review.save")
        agent = None
        try:
            agent = WorldAdapter.load(str(path))
            report = _inspect_graph(agent)
        finally:
            if agent is not None:
                with contextlib.suppress(Exception):
                    agent.close()
    report.update({
        "schema": "ocelot.experiments_control_gate_review.v1",
        "status": "untrusted_present" if (
            report["confident_outcomes_untrusted"]
            or report["confident_handoffs_untrusted"]) else "clean",
        "experiments_generation": int(manifest.get("generation") or 0),
        "experiments_checkpoint_sha256": str(
            manifest.get("checkpoint_sha256") or ""),
        "read_only": True,
        "fail_closed_gate": (
            "confirmed_gap/refuted_gap requires controls_present=1, "
            "control_total>=1, control_passes==control_total, zero "
            "false_positives/forbidden_effects, and the corresponding "
            "positive gate (confirmed requires positive_passes==0)"),
    })
    untrusted = bool(report["confident_outcomes_untrusted"]
                     or report["confident_handoffs_untrusted"])
    return (EXIT_UNTRUSTED if (fail_on_untrusted and untrusted) else EXIT_OK), report


def verify(experiments_state: Path) -> tuple[int, dict]:
    manifest, _ckpt, data = _verify_experiments(experiments_state)
    rules, policy = _guard_bundle()
    with tempfile.TemporaryDirectory(prefix="ecg-verify-") as td:
        tmp = Path(td)
        guarded = _guarded_candidate_bytes(data, rules, policy, tmp)
        proof = _verify_candidate_bytes(guarded, tmp)
    return EXIT_OK, {
        "schema": "ocelot.experiments_control_gate_verify.v1",
        "status": "verified",
        "experiments_generation": int(manifest.get("generation") or 0),
        "experiments_checkpoint_sha256": str(
            manifest.get("checkpoint_sha256") or ""),
        "rule_sha256": _sha_obj(rules),
        "rule_names": [str(r.get("name") or "") for r in rules],
        "proof": proof,
        "read_only": True,
    }


def apply(experiments_state: Path, guard_state: Path, *, reason: str,
          confirm_reviewed: bool) -> dict:
    if not confirm_reviewed:
        raise GuardError("--confirm-reviewed is required for apply")
    exp_root = Path(experiments_state).expanduser().resolve()
    guard_root = Path(guard_state).expanduser().resolve()
    if (exp_root / "STOP").exists() or (guard_root / "STOP").exists():
        raise StopFlagged("STOP flag present")
    _guard_state_dirs(guard_root)
    manifest, ckpt_path, data = _verify_experiments(exp_root)
    rules, policy = _guard_bundle()
    lock_path = exp_root / "experiments.lock"
    handle = _acquire_lock(lock_path)
    try:
        manifest, ckpt_path, data = _verify_experiments(exp_root)
        if (exp_root / "STOP").exists():
            raise StopFlagged("STOP flag present before apply")
        with tempfile.TemporaryDirectory(prefix="ecg-apply-") as td:
            tmp = Path(td)
            guarded = _guarded_candidate_bytes(data, rules, policy, tmp)
            proof = _verify_candidate_bytes(guarded, tmp)
        pre_sha = _sha_bytes(data)
        generation = int(manifest.get("generation") or 0) + 1
        filename = f"gen-{generation:06d}.save"
        dest = (exp_root / "checkpoints" / filename).resolve()
        dest.relative_to(exp_root)
        _write_fsync(dest, guarded, mode=0o600)
        post_sha = _sha_bytes(guarded)
        loaded = WorldAdapter.load(str(dest))
        try:
            stats = {
                "nodes": int(loaded.s.node_count()),
                "edges": int(loaded.s.edge_count()),
                "rules": len(loaded.inner.export_rules()),
            }
        finally:
            with contextlib.suppress(Exception):
                loaded.close()
        new_manifest = dict(manifest)
        new_manifest.update({
            "schema": EXPERIMENTS_COMMIT_SCHEMA,
            "generation": generation,
            "phase": "control_gate_guard",
            "label": "experiments_control_gate_guard_install",
            "updated_at": _now_iso(),
            "active_checkpoint": f"checkpoints/{filename}",
            "checkpoint_sha256": post_sha,
            "checkpoint_bytes": len(guarded),
            "graph": stats,
        })
        snapshots = list(manifest.get("snapshots") or [])
        snapshots.append({
            "generation": generation,
            "file": f"checkpoints/{filename}",
            "sha256": post_sha,
            "bytes": len(guarded),
            "label": "experiments_control_gate_guard_install",
            "created_at": _now_iso(),
            "nodes": stats["nodes"],
            "edges": stats["edges"],
            "rules": stats["rules"],
            "phase": "control_gate_guard",
        })
        new_manifest["snapshots"] = snapshots[-8:]
        counters = dict(new_manifest.get("counters") or {})
        counters["control_gate_guard_applications"] = int(
            counters.get("control_gate_guard_applications") or 0) + 1
        new_manifest["counters"] = counters
        _write_fsync(guard_root / "pre_apply.save", data, mode=0o600)
        applied = {
            "schema": GUARD_SCHEMA,
            "status": "applied",
            "reason": str(reason or ""),
            "pre_apply_generation": int(manifest.get("generation") or 0),
            "pre_apply_sha256": pre_sha,
            "post_apply_generation": generation,
            "post_apply_sha256": post_sha,
            "rule_sha256": _sha_obj(rules),
            "rule_names": [str(r.get("name") or "") for r in rules],
            "verification": proof,
            "cursor_preserved": dict(manifest.get("cursor") or {}),
            "outbox_ledger_preserved": dict(
                manifest.get("outbox_ledger") or {}),
            "experiments_state": str(exp_root),
            "applied_at": _now_iso(),
        }
        _atomic_json(exp_root / "commit.json", new_manifest)
        _atomic_json(guard_root / "applied.json", applied)
        return applied
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            handle.close()


def rollback(experiments_state: Path, guard_state: Path, *, reason: str) -> dict:
    exp_root = Path(experiments_state).expanduser().resolve()
    guard_root = Path(guard_state).expanduser().resolve()
    if (exp_root / "STOP").exists() or (guard_root / "STOP").exists():
        raise StopFlagged("STOP flag present")
    applied_path = guard_root / "applied.json"
    pre_path = guard_root / "pre_apply.save"
    if not applied_path.is_file() or not pre_path.is_file():
        raise VerifyFailed("no applied guard record/snapshot to roll back")
    applied = json.loads(applied_path.read_text(encoding="utf-8"))
    pre_data = pre_path.read_bytes()
    pre_sha = str(applied.get("pre_apply_sha256") or "")
    if _sha_bytes(pre_data) != pre_sha:
        raise CorruptState("retained pre-apply snapshot hash mismatch")
    manifest, _ckpt, _data = _verify_experiments(exp_root)
    handle = _acquire_lock(exp_root / "experiments.lock")
    try:
        manifest, _ckpt, _data = _verify_experiments(exp_root)
        generation = int(manifest.get("generation") or 0) + 1
        filename = f"gen-{generation:06d}.save"
        dest = (exp_root / "checkpoints" / filename).resolve()
        dest.relative_to(exp_root)
        _write_fsync(dest, pre_data, mode=0o600)
        loaded = WorldAdapter.load(str(dest))
        try:
            stats = {
                "nodes": int(loaded.s.node_count()),
                "edges": int(loaded.s.edge_count()),
                "rules": len(loaded.inner.export_rules()),
            }
        finally:
            with contextlib.suppress(Exception):
                loaded.close()
        new_manifest = dict(manifest)
        new_manifest.update({
            "schema": EXPERIMENTS_COMMIT_SCHEMA,
            "generation": generation,
            "phase": "control_gate_guard_rollback",
            "label": "experiments_control_gate_guard_rollback",
            "updated_at": _now_iso(),
            "active_checkpoint": f"checkpoints/{filename}",
            "checkpoint_sha256": pre_sha,
            "checkpoint_bytes": len(pre_data),
            "graph": stats,
        })
        snapshots = list(manifest.get("snapshots") or [])
        snapshots.append({
            "generation": generation,
            "file": f"checkpoints/{filename}",
            "sha256": pre_sha,
            "bytes": len(pre_data),
            "label": "experiments_control_gate_guard_rollback",
            "created_at": _now_iso(),
            "nodes": stats["nodes"],
            "edges": stats["edges"],
            "rules": stats["rules"],
            "phase": "control_gate_guard_rollback",
        })
        new_manifest["snapshots"] = snapshots[-8:]
        counters = dict(new_manifest.get("counters") or {})
        counters["rollbacks"] = int(counters.get("rollbacks") or 0) + 1
        new_manifest["counters"] = counters
        _atomic_json(exp_root / "commit.json", new_manifest)
        result = {
            "schema": "ocelot.experiments_control_gate_guard_rollback.v1",
            "status": "rolled_back",
            "new_generation": generation,
            "restored_sha256": pre_sha,
            "reason": str(reason or ""),
            "cursor_preserved": dict(manifest.get("cursor") or {}),
            "outbox_ledger_preserved": dict(
                manifest.get("outbox_ledger") or {}),
            "rolled_back_at": _now_iso(),
        }
        with contextlib.suppress(OSError):
            applied_path.unlink()
        return result
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            handle.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Experiments control-gate fail-closed review/guard upgrade")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("review", "verify", "apply", "rollback"):
        p = sub.add_parser(name)
        p.add_argument("--experiments-state", default=DEFAULT_EXPERIMENTS_STATE)
        p.add_argument("--state", default=DEFAULT_GUARD_STATE)
        if name == "review":
            p.add_argument("--fail-on-untrusted", action="store_true")
        if name == "apply":
            p.add_argument("--reason", default="")
            p.add_argument("--confirm-reviewed", action="store_true")
        if name == "rollback":
            p.add_argument("--reason", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "review":
            code, result = review(
                Path(args.experiments_state),
                fail_on_untrusted=bool(args.fail_on_untrusted))
            print(json.dumps(result, sort_keys=True))
            return code
        if args.command == "verify":
            code, result = verify(Path(args.experiments_state))
            print(json.dumps(result, sort_keys=True))
            return code
        if args.command == "apply":
            result = apply(
                Path(args.experiments_state), Path(args.state),
                reason=args.reason,
                confirm_reviewed=bool(args.confirm_reviewed))
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "rollback":
            result = rollback(
                Path(args.experiments_state), Path(args.state),
                reason=args.reason)
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
    except VerifyFailed as exc:
        print(json.dumps({"status": "verification_failed",
                          "error": str(exc)}, sort_keys=True))
        return EXIT_VERIFY
    except LeaseHeld as exc:
        print(json.dumps({"status": "lease_held", "error": str(exc)},
                         sort_keys=True))
        return EXIT_LEASE
    except StopFlagged as exc:
        print(json.dumps({"status": "stopped_by_flag", "error": str(exc)},
                         sort_keys=True))
        return EXIT_STOP
    except CorruptState as exc:
        print(json.dumps({"status": "corrupt_state", "error": str(exc)},
                         sort_keys=True))
        return EXIT_CORRUPT
    except GuardError as exc:
        print(json.dumps({"status": "error", "error": str(exc)},
                         sort_keys=True))
        return int(getattr(exc, "exit_code", EXIT_ERROR))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
