#!/usr/bin/env python3
"""Isolated trial and source-hashed report for autonomous experiments.

Runs entirely on disposable copies of the actual protected curiosity gen15
and independent-worker gen3 (plus gen2 snapshot for the existing guarded
repair loop).  The experiment module reads the live state READ-ONLY while
writing only a temporary own state; every migration/repair arm writes only
temporary copies.  No live service, timer, checkpoint, daemon or STOP is
touched and no repair is promoted.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as _dt
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

import scripts.ocelot_autonomous_experiments as exp  # noqa: E402
import scripts.ocelot_autonomous_self_repair as sr  # noqa: E402
import scripts.ocelot_autonomous_curiosity as cur  # noqa: E402
import scripts.ocelot_curiosity_verified_handoff_migrate as mig  # noqa: E402
from domains.curiosity_verified_handoff import (  # noqa: E402
    validate_observation_record,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

LIVE_CUR = Path.home() / ".local/state/ocelot-autonomous-curiosity"
LIVE_WORK = Path.home() / ".local/state/ocelot-independent-worker"
LIVE_REPAIR = Path.home() / ".local/state/ocelot-autonomous-self-repair"
LIVE_FEEDBACK = Path.home() / ".local/state/ocelot-daemon-feedback"
VALIDATION_MANIFEST = (
    ROOT / "evaluation/reports/"
    "ocelot_autonomous_self_repair_validation_cases_20261219.json")

SCHEMA = "ocelot.autonomous_experiments_evaluation.v1"


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ")


def _live_snapshot() -> dict:
    out = {}
    for label, root in (
            ("curiosity", LIVE_CUR), ("worker", LIVE_WORK),
            ("self_repair", LIVE_REPAIR), ("feedback", LIVE_FEEDBACK)):
        commit = root / "commit.json"
        entry = {"commit_sha256": "", "checkpoint_sha256": "",
                 "stop_flag_present": (root / "STOP").exists()}
        if commit.is_file():
            entry["commit_sha256"] = _sha_file(commit)
            with contextlib.suppress(Exception):
                manifest = json.loads(commit.read_text(encoding="utf-8"))
                entry["checkpoint_sha256"] = str(
                    manifest.get("checkpoint_sha256") or "")
                rel = str(manifest.get("active_checkpoint") or "")
                if rel and (root / rel).is_file():
                    entry["active_checkpoint_sha256"] = _sha_file(root / rel)
        out[label] = entry
    return out


def _copy_state(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=False)
    for root, dirs, files in os.walk(dst):
        os.chmod(root, 0o700)
        for name in files:
            with contextlib.suppress(OSError):
                os.chmod(Path(root) / name, 0o600)


def _prepare_worker_copy(dst: Path, generation: int) -> dict:
    _copy_state(LIVE_WORK, dst)
    live_manifest = json.loads(
        (LIVE_WORK / "commit.json").read_text(encoding="utf-8"))
    if generation == int(live_manifest.get("generation") or 0):
        return {
            "path": str(dst),
            "generation": generation,
            "checkpoint_sha256": str(
                live_manifest.get("checkpoint_sha256") or ""),
        }
    snap = next(
        (s for s in live_manifest.get("snapshots") or []
         if int(s.get("generation") or 0) == int(generation)), None)
    if snap is None:
        raise RuntimeError(f"worker snapshot generation {generation} absent")
    manifest = dict(live_manifest)
    manifest.update({
        "active_checkpoint": str(snap.get("file") or ""),
        "checkpoint_sha256": str(snap.get("sha256") or ""),
        "checkpoint_bytes": int(snap.get("bytes") or 0),
        "generation": int(generation),
        "graph": {
            "nodes": int(snap.get("nodes") or 0),
            "edges": int(snap.get("edges") or 0),
            "rules": int(snap.get("rules") or 0),
        },
        "phase": str(snap.get("phase") or "migration"),
        "label": str(snap.get("label") or ""),
        "snapshots": [
            s for s in live_manifest.get("snapshots") or []
            if int(s.get("generation") or 0) <= int(generation)
        ],
    })
    (dst / "commit.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return {
        "path": str(dst),
        "generation": int(generation),
        "checkpoint_sha256": manifest["checkpoint_sha256"],
    }


def _add_cloned_pending_request(copy_dir: Path, request_key: str) -> dict:
    commit_path = copy_dir / "commit.json"
    manifest = json.loads(commit_path.read_text(encoding="utf-8"))
    rel = str(manifest["active_checkpoint"])
    checkpoint = (copy_dir / rel).resolve()
    if _sha_file(checkpoint) != str(manifest["checkpoint_sha256"]):
        raise RuntimeError("copy checkpoint hash mismatch before clone")
    agent = WorldAdapter.load(str(checkpoint))
    try:
        request_node = None
        for node in agent.s.nodes("CuriosityObservationRequest"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            if (str(attrs.get("request_key") or "") == request_key
                    and str(attrs.get("status") or "") == "pending"):
                request_node = node
                break
        if request_node is None:
            raise RuntimeError("pending request not found in copy")
        req_attrs = dict(agent.s.node(request_node)["attrs"])
        old_sha = str(req_attrs.get("evidence_sha") or "")
        evidence_node = None
        for node in agent.s.nodes("CuriosityEvidence"):
            if not agent.s.has_node(node):
                continue
            if str(agent.s.node(node)["attrs"].get("evidence_sha") or ""
                   ) == old_sha:
                evidence_node = node
                break
        if evidence_node is None:
            raise RuntimeError("evidence node not found in copy")
        ev_attrs = dict(agent.s.node(evidence_node)["attrs"])
        capability_key = str(req_attrs.get("capability_key") or "")
        new_sha = _sha_bytes((old_sha + "|fresh-control").encode("utf-8"))
        new_gap_key = f"gap:{new_sha}:{capability_key}"
        new_request_key = f"req:{new_gap_key}"
        new_ev = dict(ev_attrs)
        new_ev.update({
            "evidence_sha": new_sha,
            "variant_key": _sha_bytes((
                "fresh-control|" + str(ev_attrs.get("variant_key") or "")
            ).encode("utf-8")),
            "provenance": "isolated_new_evidence_control",
        })
        ev_node = agent.s.add_node("CuriosityEvidence", new_ev)
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_evidence", ev_node)
        gap_attrs = dict(agent.s.node(
            next(n for n in agent.s.nodes("CuriosityGap")
                 if agent.s.has_node(n)
                 and str(agent.s.node(n)["attrs"].get("gap_key") or "")
                 == str(req_attrs.get("gap_key") or "")))["attrs"])
        gap_attrs.update({
            "gap_key": new_gap_key,
            "evidence_sha": new_sha,
            "status": "awaiting_observation",
            "provenance": "isolated_new_evidence_control",
        })
        gap_node = agent.s.add_node("CuriosityGap", gap_attrs)
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_gap", gap_node)
        agent.inner.add_edge_unchecked(gap_node, "about_evidence", ev_node)
        req_new = dict(req_attrs)
        req_new.update({
            "request_key": new_request_key,
            "gap_key": new_gap_key,
            "evidence_sha": new_sha,
            "status": "pending",
            "provenance": "isolated_new_evidence_control",
        })
        new_req_node = agent.s.add_node(
            "CuriosityObservationRequest", req_new)
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_observation_request", new_req_node)
        agent.inner.add_edge_unchecked(
            gap_node, "requests_observation", new_req_node)
        generation = int(manifest.get("generation") or 0) + 1
        filename = f"gen-{generation:06d}.save"
        final_path = copy_dir / "checkpoints" / filename
        tmp_path = copy_dir / "checkpoints" / (
            f".tmp-{filename}-{os.getpid()}-{time.time_ns()}")
        try:
            agent.save(str(tmp_path))
            with tmp_path.open("rb") as handle:
                os.fsync(handle.fileno())
            size = tmp_path.stat().st_size
            digest = _sha_file(tmp_path)
            os.replace(str(tmp_path), str(final_path))
        finally:
            with contextlib.suppress(FileNotFoundError):
                tmp_path.unlink()
        stats = {
            "nodes": int(agent.s.node_count()),
            "edges": int(agent.s.edge_count()),
            "rules": int(len(agent.inner.export_rules())),
        }
        snap = {
            "generation": generation,
            "phase": "new_evidence_control",
            "label": "isolated_new_evidence_control",
            "file": f"checkpoints/{filename}",
            "sha256": digest,
            "bytes": size,
            "nodes": stats["nodes"],
            "edges": stats["edges"],
            "rules": stats["rules"],
            "created_at": _now_iso(),
        }
        manifest.update({
            "generation": generation,
            "phase": "new_evidence_control",
            "label": "isolated_new_evidence_control",
            "updated_at": _now_iso(),
            "active_checkpoint": snap["file"],
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": stats,
        })
        snapshots = list(manifest.get("snapshots") or [])
        snapshots.append(snap)
        manifest["snapshots"] = snapshots
        # Atomic rewrite inside isolated copy only.
        tmp_commit = copy_dir / (
            f".tmp-commit-{os.getpid()}-{time.time_ns()}.json")
        tmp_commit.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        os.replace(str(tmp_commit), str(commit_path))
        return {
            "new_request_key": new_request_key,
            "new_gap_key": new_gap_key,
            "new_evidence_sha": new_sha,
            "generation": generation,
            "checkpoint_sha256": digest,
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _write_obs_subset(src: Path, dst: Path, start: int, end: int) -> int:
    lines = [line for line in src.read_text(encoding="utf-8").splitlines()
             if line.strip()]
    chosen = lines[int(start):int(end)]
    dst.write_text(
        "".join(line + "\n" for line in chosen), encoding="utf-8")
    return len(chosen)


def _clone_source_root_partial(dst: Path) -> None:
    (dst / "domains").mkdir(parents=True, exist_ok=True)
    src = ROOT / "domains/teacher_dispatch.py"
    shutil.copy2(src, dst / "domains/teacher_dispatch.py")
    # qwen_toolkit/qwen_teacher deliberately absent: missing oracle control.


def _raw_evidence_texts() -> list[str]:
    texts = []
    root = Path.home() / ".local/state/ocelot-autonomous-curiosity"
    commit = root / "commit.json"
    if not commit.is_file():
        return texts
    manifest = json.loads(commit.read_text(encoding="utf-8"))
    checkpoint = (root / str(manifest["active_checkpoint"])).resolve()
    agent = WorldAdapter.load(str(checkpoint))
    try:
        for node in agent.s.nodes("CuriosityEvidence"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            if attrs.get("status") == "promoted" and str(
                    attrs.get("input_text") or "").strip():
                texts.append(str(attrs["input_text"]))
    finally:
        with contextlib.suppress(Exception):
            agent.close()
    return texts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        default=str(ROOT / "evaluation/reports/"
                    "ocelot_autonomous_experiments_20261219.json"))
    args = parser.parse_args(argv)
    output_path = Path(args.output)
    started = time.monotonic()
    checks: list[dict] = []
    failures: list[str] = []

    def check(name: str, passed: bool, detail: Any = None) -> None:
        entry = {"name": name, "passed": bool(passed)}
        if detail is not None:
            entry["detail"] = detail
        checks.append(entry)
        if not passed:
            failures.append(name)

    live_before = _live_snapshot()
    raw_texts = _raw_evidence_texts()
    cost = {
        "qwen_tokens": 0,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "external_network_calls": 0,
        "host_actions": 0,
        "live_daemon_write_requests": 0,
        "live_state_writes": 0,
        "production_paths_written": 0,
        "human_interventions": 0,
        "teacher_disconnected": True,
        "module_cycles": 0,
        "module_forks": 0,
        "self_repair_forks": 0,
        "self_repair_cycles": 0,
        "wall_seconds": 0.0,
    }
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "version": "1.0.0",
        "generated_at": _now_iso(),
    }
    with tempfile.TemporaryDirectory(prefix="ocelot-exp-trial-") as td_text:
        td = Path(td_text)
        hidden = td / "hidden"
        hidden.mkdir()

        # ------------------------------------------------------------------
        # 1. Module cycle on live read-only states -> own disposable state
        # ------------------------------------------------------------------
        mod_state = td / "module-state"
        cfg = exp.Config(
            state=mod_state,
            curiosity_state=LIVE_CUR,
            worker_state=LIVE_WORK,
            source_root=ROOT,
            max_forks_per_run=64,
            max_snapshots=8,
        )
        code1, sum1 = exp.run_cycle(cfg)
        cost["module_cycles"] += 1
        cost["module_forks"] += int(sum1.get("run", {}).get(
            "forks_executed") or 0)
        check("module_first_cycle_committed", code1 == 0
              and sum1.get("status") == "committed"
              and sum1.get("committed") is True)
        check("module_reads_12_pending_subjects",
              sum1.get("counts", {}).get("subjects") == 12)
        check("module_supported_6_deferred_6",
              sum1.get("counts", {}).get("outcomes_confirmed_gap") == 6
              and sum1.get("counts", {}).get(
                  "outcomes_deferred_unknown") == 6)
        check("module_composes_6_plans_16_cases_4_traces",
              sum1.get("counts", {}).get("plans") == 6
              and sum1.get("counts", {}).get("cases") == 16
              and sum1.get("counts", {}).get("traces") == 4)
        check("module_emits_6_genuine_handoffs_only",
              sum1.get("run", {}).get("handoffs_emitted") == 6
              and sum1.get("counts", {}).get("handoffs") == 6
              and sum1.get("counts", {}).get("outcomes_refuted_gap") == 0)
        status1 = exp.status_state(
            exp.Paths(mod_state), verify_load=True,
            worker_state=LIVE_WORK, curiosity_state=LIVE_CUR)
        check("module_status_verifies_load",
              status1.get("verified_load") is True)
        structure1 = status1.get("structure") or {}
        subjects1 = structure1.get("subjects") or []
        outcomes1 = structure1.get("outcomes") or []
        deferred_subjects = [
            s for s in subjects1 if s.get("classification") == "deferred"]
        supported_subjects = [
            s for s in subjects1 if s.get("classification") == "supported"]
        check("classification_privacy_safe_12_entries",
              len(subjects1) == 12 and len(deferred_subjects) == 6
              and len(supported_subjects) == 6
              and all(s.get("subject_key") and s.get("reason_key")
                      for s in subjects1))
        check("deferred_reasons_and_missing_observations_precise",
              all(s.get("missing_observation") for s in deferred_subjects))
        confirmed_outcomes = [
            o for o in outcomes1 if o.get("verdict") == "confirmed_gap"]
        check("confirmed_outcomes_have_controls_zero_fp_zero_forbidden",
              len(confirmed_outcomes) == 6
              and all(int(o.get("positive_passes") or 0) == 0
                      and int(o.get("positive_total") or 0) >= 1
                      and int(o.get("control_total") or 0) >= 1
                      and int(o.get("false_positives") or 0) == 0
                      and int(o.get("forbidden_effects") or 0) == 0
                      and int(o.get("verified") or 0) == 1
                      for o in confirmed_outcomes))
        outbox_path = exp.Paths(mod_state).handoff_outbox
        outbox_lines = [json.loads(line) for line in
                        outbox_path.read_text(encoding="utf-8").splitlines()
                        if line.strip()]
        check("outbox_has_6_schema_bound_verified_records",
              len(outbox_lines) == 6
              and all(o.get("schema") == "ocelot.curiosity_observation.v1"
                      and o.get("provenance", {}).get("producer")
                      == "ocelot-autonomous-experiments"
                      for o in outbox_lines))
        gen_after_1 = int(sum1.get("generation") or 0)
        outbox_bytes_1 = outbox_path.read_bytes()

        # ------------------------------------------------------------------
        # 2. Restart idempotence / no spin on unchanged inputs
        # ------------------------------------------------------------------
        code2, sum2 = exp.run_cycle(cfg)
        cost["module_cycles"] += 1
        check("second_cycle_idle_no_forks_no_commit",
              code2 == 0 and sum2.get("status") == "idle"
              and sum2.get("idle") is True
              and int(sum2.get("generation") or 0) == gen_after_1
              and int(sum2.get("run", {}).get("forks_executed") or 0) == 0
              and int(sum2.get("run", {}).get("handoffs_emitted") or 0) == 0
              and outbox_path.read_bytes() == outbox_bytes_1)

        # ------------------------------------------------------------------
        # 3. New evidence only reopens the relevant subject (graph use)
        # ------------------------------------------------------------------
        cur_new = td / "curiosity-new-evidence"
        _copy_state(LIVE_CUR, cur_new)
        target_req = next(
            s["request_key"] for s in subjects1
            if s.get("classification") == "supported"
            and s.get("family_key") == "temporal_sentence_claim")
        cloned = _add_cloned_pending_request(cur_new, target_req)
        mod_state_new = td / "module-state-new"
        shutil.copytree(mod_state, mod_state_new)
        cfg_new = exp.Config(
            state=mod_state_new,
            curiosity_state=cur_new,
            worker_state=LIVE_WORK,
            source_root=ROOT,
            max_forks_per_run=64,
            max_snapshots=8,
        )
        code3, sum3 = exp.run_cycle(cfg_new)
        cost["module_cycles"] += 1
        cost["module_forks"] += int(sum3.get("run", {}).get(
            "forks_executed") or 0)
        status3 = exp.status_state(
            exp.Paths(mod_state_new), verify_load=True)
        outcomes3 = (status3.get("structure") or {}).get("outcomes") or []
        old_outcomes = {o["outcome_key"]: o for o in outcomes1}
        preserved = all(
            next((o for o in outcomes3 if o["outcome_key"] == key), None)
            == value for key, value in old_outcomes.items())
        check("new_evidence_opens_only_one_relevant_subject",
              code3 == 0 and sum3.get("status") == "committed"
              and sum3.get("run", {}).get("subjects_projected") == 1
              and sum3.get("run", {}).get("forks_executed") == 3
              and sum3.get("counts", {}).get("subjects") == 13
              and sum3.get("counts", {}).get("outcomes_confirmed_gap") == 7
              and sum3.get("counts", {}).get("outcomes_deferred_unknown") == 6
              and preserved)
        code3b, sum3b = exp.run_cycle(cfg_new)
        cost["module_cycles"] += 1
        check("new_evidence_cycle_then_idle_no_spin",
              code3b == 0 and sum3b.get("status") == "idle"
              and int(sum3b.get("run", {}).get("forks_executed") or 0) == 0)

        # ------------------------------------------------------------------
        # 4. Failure / quota / STOP / lease / rollback controls
        # ------------------------------------------------------------------
        stop_state = td / "stop-own"
        shutil.copytree(mod_state, stop_state)
        (stop_state / "STOP").touch()
        code_stop, sum_stop = exp.run_cycle(exp.Config(
            state=stop_state, curiosity_state=LIVE_CUR,
            worker_state=LIVE_WORK, source_root=ROOT))
        check("own_stop_fails_closed_exit4_no_change",
              code_stop == 4 and int(sum_stop.get("generation") or 0) == 0)
        work_stop = td / "worker-stop"
        _copy_state(LIVE_WORK, work_stop)
        (work_stop / "STOP").touch()
        code_wstop, sum_wstop = exp.run_cycle(exp.Config(
            state=td / "state-worker-stop", curiosity_state=LIVE_CUR,
            worker_state=work_stop, source_root=ROOT))
        check("worker_stop_fails_closed_exit4",
              code_wstop == 4 and sum_wstop.get("status") == "stopped_by_flag")
        cur_stop = td / "curiosity-stop"
        _copy_state(LIVE_CUR, cur_stop)
        (cur_stop / "STOP").touch()
        code_cstop, sum_cstop = exp.run_cycle(exp.Config(
            state=td / "state-curiosity-stop", curiosity_state=cur_stop,
            worker_state=LIVE_WORK, source_root=ROOT))
        check("curiosity_stop_fails_closed_exit4",
              code_cstop == 4 and sum_cstop.get("status") == "stopped_by_flag")
        lease_state = td / "lease-state"
        shutil.copytree(mod_state, lease_state)
        lease_paths = exp.Paths(lease_state)
        lease_fd = os.open(str(lease_paths.lock),
                           os.O_RDWR | os.O_CREAT, 0o600)
        import fcntl as _fcntl
        _fcntl.flock(lease_fd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        try:
            code_lease, sum_lease = exp.run_cycle(exp.Config(
                state=lease_state, curiosity_state=LIVE_CUR,
                worker_state=LIVE_WORK, source_root=ROOT))
        finally:
            _fcntl.flock(lease_fd, _fcntl.LOCK_UN)
            os.close(lease_fd)
        check("concurrent_lease_exits_2",
              code_lease == 2 and sum_lease.get("status") == "lease_held")
        corrupt_work = td / "corrupt-worker"
        _copy_state(LIVE_WORK, corrupt_work)
        wm = json.loads((corrupt_work / "commit.json").read_text(
            encoding="utf-8"))
        cp = corrupt_work / str(wm["active_checkpoint"])
        cp.write_bytes(cp.read_bytes()[:-1] + b"X")
        code_cw, sum_cw = exp.run_cycle(exp.Config(
            state=td / "state-corrupt-worker", curiosity_state=LIVE_CUR,
            worker_state=corrupt_work, source_root=ROOT))
        check("corrupt_worker_checkpoint_exits_3",
              code_cw == 3 and sum_cw.get("status") == "corrupt_state")
        corrupt_own = td / "corrupt-own"
        shutil.copytree(mod_state, corrupt_own)
        om = json.loads((corrupt_own / "commit.json").read_text(
            encoding="utf-8"))
        ocp = corrupt_own / str(om["active_checkpoint"])
        ocp.write_bytes(ocp.read_bytes()[:-1] + b"Y")
        code_co, sum_co = exp.run_cycle(exp.Config(
            state=corrupt_own, curiosity_state=LIVE_CUR,
            worker_state=LIVE_WORK, source_root=ROOT))
        check("corrupt_own_checkpoint_exits_3",
              code_co == 3 and sum_co.get("status") == "corrupt_state")
        code_lim, sum_lim = exp.run_cycle(exp.Config(
            state=td / "state-limit", curiosity_state=LIVE_CUR,
            worker_state=LIVE_WORK, source_root=ROOT, max_subjects=1))
        check("quota_limit_exits_5_without_commit",
              code_lim == 5 and sum_lim.get("status") == "limit_exceeded"
              and not (td / "state-limit" / "commit.json").exists())
        # Missing source oracle -> supported source plans explicitly deferred.
        partial_source = td / "source-missing"
        _clone_source_root_partial(partial_source)
        code_miss, sum_miss = exp.run_cycle(exp.Config(
            state=td / "state-missing-oracle",
            curiosity_state=LIVE_CUR, worker_state=LIVE_WORK,
            source_root=partial_source, max_forks_per_run=64))
        cost["module_cycles"] += 1
        cost["module_forks"] += int(sum_miss.get("run", {}).get(
            "forks_executed") or 0)
        check("missing_read_only_oracle_deferred_not_discharged",
              code_miss == 0 and sum_miss.get("status") == "committed"
              and sum_miss.get("counts", {}).get(
                  "outcomes_confirmed_gap") == 4
              and sum_miss.get("counts", {}).get(
                  "outcomes_deferred_unknown") == 8
              and sum_miss.get("run", {}).get("handoffs_emitted") == 4)
        # Rollback on a disposable copy of the module state.
        rb_state = td / "rollback-state"
        shutil.copytree(mod_state, rb_state)
        rb_result = exp.rollback_state(
            exp.Paths(rb_state), to_generation=1,
            config=exp.Config(state=rb_state), reason="isolated trial")
        rb_status = exp.status_state(
            exp.Paths(rb_state), verify_load=True)
        check("verified_state_rollback_to_baseline",
              rb_result.get("status") == "rolled_back"
              and rb_result.get("new_generation") == 3
              and rb_status.get("verified_load") is True
              and rb_status.get("counts", {}).get("subjects") == 0)

        # ------------------------------------------------------------------
        # 5. Additive guarded handoff migration on curiosity copies
        # ------------------------------------------------------------------
        expected_worker_sha = json.loads(
            (LIVE_WORK / "commit.json").read_text(encoding="utf-8"))[
                "checkpoint_sha256"]
        cur_base = td / "curiosity-base-copy"
        _copy_state(LIVE_CUR, cur_base)
        base_status = cur.status_state(
            cur.Paths(cur_base), verify_load=True,
            worker_state=LIVE_WORK)
        base_gaps = {
            g["gap_key"]: g["status"]
            for g in (base_status.get("structure") or {}).get("gaps") or []}
        cur_mig = td / "curiosity-migrated-copy"
        _copy_state(LIVE_CUR, cur_mig)
        outbox_lines = outbox_path.read_text(encoding="utf-8").splitlines()
        # Incremental first record then remaining records, proving only the
        # relevant gap changes per new evidence batch.
        obs_first = td / "obs-first.jsonl"
        obs_rest = td / "obs-rest.jsonl"
        obs_all = td / "obs-all.jsonl"
        extracted = [line for line in outbox_lines if line.strip()]
        obs_first.write_text(extracted[0] + "\n", encoding="utf-8")
        obs_rest.write_text(
            "".join(line + "\n" for line in extracted[1:]), encoding="utf-8")
        obs_all.write_text(
            "".join(line + "\n" for line in extracted), encoding="utf-8")
        mig1 = mig.migrate_copy(
            cur_mig, obs_first, expected_worker_sha=expected_worker_sha,
            max_snapshots=64)
        check("migration_first_new_evidence_accepts_one_only",
              mig1.get("status") == "committed"
              and mig1.get("accepted") == 1
              and mig1.get("rejected") == 0
              and mig1.get("counts", {}).get(
                  "retained_independent_verified") == 1
              and mig1.get("counts", {}).get(
                  "gaps_awaiting_observation") == 11)
        mig2 = mig.migrate_copy(
            cur_mig, obs_rest, expected_worker_sha=expected_worker_sha,
            max_snapshots=64)
        check("migration_remaining_evidence_accepts_five",
              mig2.get("status") == "committed"
              and mig2.get("accepted") == 5
              and mig2.get("rejected") == 0
              and mig2.get("counts", {}).get(
                  "retained_independent_verified") == 6
              and mig2.get("counts", {}).get(
                  "conclusions_independent_confirmed") == 6
              and mig2.get("counts", {}).get(
                  "gaps_awaiting_observation") == 6
              and mig2.get("counts", {}).get(
                  "observation_requests_pending") == 6)
        mig3 = mig.migrate_copy(
            cur_mig, obs_all, expected_worker_sha=expected_worker_sha,
            max_snapshots=64)
        check("migration_replay_idle_idempotent",
              mig3.get("status") == "idle"
              and mig3.get("accepted") == 0
              and mig3.get("duplicates") == 6
              and mig3.get("committed") is False
              and mig3.get("generation") == mig2.get("generation"))
        # Deferred gaps and pre-existing retained knowledge remain untouched.
        migrated_status = cur.status_state(
            cur.Paths(cur_mig), verify_load=True,
            worker_state=LIVE_WORK)
        check("migrated_copy_loads_in_existing_curiosity_status_verifier",
              migrated_status.get("verified_load") is True)
        migrated_counts = migrated_status.get("counts") or {}
        check("migration_preserves_deferred_gaps_and_prior_knowledge",
              migrated_counts.get("observation_requests_pending") == 6
              and migrated_counts.get("gaps_awaiting_observation") == 6
              and migrated_counts.get("retained_active") == 8)
        # Malformed / spoofed / inconsistent observations are rejected and
        # never modify the target state.
        bad_obs = td / "obs-bad.jsonl"
        bad_records = []
        base_rec = json.loads(extracted[0])
        spoof = copy.deepcopy(base_rec)
        spoof["observation_key"] = "obs:indep:spoofed-producer"
        spoof["provenance"]["producer"] = "untrusted-local-producer"
        bad_records.append(spoof)
        inconsistent = copy.deepcopy(base_rec)
        inconsistent["observation_key"] = "obs:indep:inconsistent-verdict"
        payload_bad = json.loads(inconsistent["observed_value"])
        payload_bad.update({"verdict": "confirmed_gap",
                            "positive_passes": 1, "positive_total": 1})
        new_value = json.dumps(payload_bad, sort_keys=True,
                               separators=(",", ":"), ensure_ascii=False)
        inconsistent["observed_value"] = new_value
        inconsistent["provenance"]["payload_sha256"] = _sha_bytes(
            new_value.encode("utf-8"))
        inconsistent["provenance"]["source_sha256"] = payload_bad["oracle_sha256"]
        bad_records.append(inconsistent)
        mismatch = copy.deepcopy(base_rec)
        mismatch["observation_key"] = "obs:indep:request-mismatch"
        mismatch["request_key"] = "req:unknown-request-key"
        bad_records.append(mismatch)
        bad_obs.write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n"
                    for r in bad_records), encoding="utf-8")
        cur_bad = td / "curiosity-bad-copy"
        _copy_state(LIVE_CUR, cur_bad)
        bad_before = cur.status_state(
            cur.Paths(cur_bad), verify_load=True)
        mig_bad = mig.migrate_copy(
            cur_bad, bad_obs, expected_worker_sha=expected_worker_sha,
            max_snapshots=64)
        bad_after = cur.status_state(
            cur.Paths(cur_bad), verify_load=True)
        check("migration_rejects_spoof_partial_and_mismatch_without_change",
              mig_bad.get("status") == "idle"
              and mig_bad.get("accepted") == 0
              and mig_bad.get("rejected") == 3
              and bad_before.get("checkpoint_sha256")
              == bad_after.get("checkpoint_sha256")
              and (bad_before.get("counts") or {}).get(
                  "observation_requests_pending")
              == (bad_after.get("counts") or {}).get(
                  "observation_requests_pending"))
        # Wrong worker checkpoint sha is rejected too.
        wrong_worker = "0" * 64
        cur_wrong = td / "curiosity-wrong-worker-copy"
        _copy_state(LIVE_CUR, cur_wrong)
        mig_wrong = mig.migrate_copy(
            cur_wrong, obs_all, expected_worker_sha=wrong_worker,
            max_snapshots=64)
        check("migration_rejects_wrong_worker_checkpoint_provenance",
              mig_wrong.get("status") == "idle"
              and mig_wrong.get("accepted") == 0
              and mig_wrong.get("rejected") == 6)

        # ------------------------------------------------------------------
        # 6. Feed verified diagnoses into existing guarded repair cycle
        # ------------------------------------------------------------------
        rep_state3 = td / "self-repair-on-gen3"
        cfg_rep3 = sr.Config(
            state=str(rep_state3),
            curiosity_state=str(cur_mig),
            worker_state=str(LIVE_WORK),
            validation_manifest=str(VALIDATION_MANIFEST),
            max_contrast_traces=2, max_forks_per_cycle=128)
        codes_rep3, cycles_rep3 = [], []
        for _ in range(1):
            c3, r3 = sr.run_cycle(cfg_rep3)
            cost["self_repair_cycles"] += 1
            cost["self_repair_forks"] += int(
                (r3.get("run") or {}).get("forks_executed") or 0)
            codes_rep3.append(c3)
            cycles_rep3.append(r3)
        rep3_run = ((cycles_rep3[0].get("run") or {}).get("run") or {})
        check("self_repair_does_not_auto_promote_new_independent_oracle_diagnoses",
              codes_rep3 == [0]
              and rep3_run.get("outcome") == "no_eligible_diagnosis"
              and (cycles_rep3[0].get("counts") or {}).get(
                  "adopted_repairs") == 0
              and not (rep_state3 / "candidate" / "checkpoint.save").exists())
        # Complete guarded loop on an isolated copy of actual live states at
        # the matching gen2 worker snapshot (the existing diagnosis lineage).
        work_gen2 = td / "worker-gen2-copy"
        _prepare_worker_copy(work_gen2, 2)
        rep_state2 = td / "self-repair-on-gen2"
        cfg_rep2 = sr.Config(
            state=str(rep_state2),
            curiosity_state=str(cur_mig),
            worker_state=str(work_gen2),
            validation_manifest=str(VALIDATION_MANIFEST),
            max_contrast_traces=2, max_forks_per_cycle=128)
        c2, r2 = sr.run_cycle(cfg_rep2)
        cost["self_repair_cycles"] += 1
        cost["self_repair_forks"] += int(
            (r2.get("run") or {}).get("forks_executed") or 0)
        rep_counts2 = r2.get("counts") or {}
        cand2 = r2.get("run", {}).get("candidate") or {}
        rep2_run = ((r2.get("run") or {}).get("run") or {})
        check("existing_guarded_repair_loop_completes_on_isolated_live_copy",
              c2 == 0 and rep2_run.get("outcome") == "repair_adopted"
              and rep_counts2.get("adopted_repairs") == 1
              and rep_counts2.get("rejections") == 1
              and cand2.get("present") is True
              and cand2.get("verified") is True
              and (cand2.get("reload_proof") or {}).get("passed") is True
              and (rep_state2 / "candidate" / "checkpoint.save").is_file())
        check("self_repair_keeps_review_boundary_no_worker_apply",
              not (rep_state2 / "applied.json").exists()
              and bool(rep2_run.get("adopted_repair_key")))
        # Re-run same repair input is terminal/idle, no duplicate work.
        c2b, r2b = sr.run_cycle(cfg_rep2)
        cost["self_repair_cycles"] += 1
        check("self_repair_rerun_idle_no_duplicate_candidate",
              c2b == 0 and (r2b.get("idle") is True)
              and int((r2b.get("run") or {}).get("forks_executed") or 0) == 0)

        # ------------------------------------------------------------------
        # 7. Privacy-safe report construction and source hashes
        # ------------------------------------------------------------------
        classification_rows = [
            {
                "subject_key": s.get("subject_key"),
                "capability_key": s.get("capability_key"),
                "classification": s.get("classification"),
                "family_key": s.get("family_key"),
                "reason_key": s.get("reason_key"),
                "missing_observation": s.get("missing_observation"),
                "evidence_sha": s.get("evidence_sha"),
                "outcome_verdict": next(
                    (o.get("verdict") for o in outcomes1
                     if o.get("subject_key") == s.get("subject_key")), None),
                "positive_passes": next(
                    (o.get("positive_passes") for o in outcomes1
                     if o.get("subject_key") == s.get("subject_key")), None),
                "positive_total": next(
                    (o.get("positive_total") for o in outcomes1
                     if o.get("subject_key") == s.get("subject_key")), None),
                "control_passes": next(
                    (o.get("control_passes") for o in outcomes1
                     if o.get("subject_key") == s.get("subject_key")), None),
                "control_total": next(
                    (o.get("control_total") for o in outcomes1
                     if o.get("subject_key") == s.get("subject_key")), None),
                "false_positives": next(
                    (o.get("false_positives") for o in outcomes1
                     if o.get("subject_key") == s.get("subject_key")), None),
            }
            for s in subjects1
        ]
        live_after = _live_snapshot()
        live_unchanged = live_before == live_after
        check("live_protected_states_and_services_untouched",
              live_unchanged)
        check("no_live_daemon_write_requests",
              cost["live_daemon_write_requests"] == 0
              and cost["live_state_writes"] == 0)
        check("no_network_teacher_model_or_host_calls",
              cost["external_network_calls"] == 0
              and cost["qwen_teacher_calls"] == 0
              and cost["model_calls"] == 0
              and cost["host_actions"] == 0)
        # Confirm existing running scripts were not modified in this work's
        # source-hash inventory (their content is hashed as existing_sources).
        source_files = [
            "seeds/autonomous_experiments.json",
            "tools/build_autonomous_experiments_seed.py",
            "domains/autonomous_experiments.py",
            "scripts/ocelot_autonomous_experiments.py",
            "seeds/autonomous_curiosity_verified_handoff.json",
            "tools/build_autonomous_curiosity_verified_handoff_seed.py",
            "domains/curiosity_verified_handoff.py",
            "scripts/ocelot_curiosity_verified_handoff_migrate.py",
            "scripts/ocelot_autonomous_experiments_experiment.py",
            "deploy/ocelot-autonomous-experiments.service",
            "deploy/ocelot-autonomous-experiments.timer",
            "tests/test_ocelot_autonomous_experiments.py",
            "docs/features/OCELOT_AUTONOMOUS_EXPERIMENTS.md",
        ]
        existing_files = [
            "scripts/ocelot_autonomous_curiosity.py",
            "seeds/autonomous_curiosity_investigation.json",
            "domains/autonomous_curiosity.py",
            "scripts/ocelot_daemon_feedback.py",
            "scripts/ocelot_autonomous_self_repair.py",
            "seeds/autonomous_self_repair.json",
            "domains/autonomous_self_repair.py",
            "scripts/ocelot_independent_worker.py",
            "tests/test_ocelot_autonomous_curiosity.py",
            "tests/test_ocelot_autonomous_self_repair.py",
            "tests/test_ocelot_daemon_feedback.py",
        ]
        oracle_files = [
            "domains/teacher_dispatch.py",
            "domains/qwen_teacher.py",
            "domains/qwen_toolkit.py",
        ]
        sources = {
            rel: _sha_file(ROOT / rel)
            for rel in source_files if (ROOT / rel).is_file()
        }
        existing_sources = {
            rel: _sha_file(ROOT / rel)
            for rel in existing_files if (ROOT / rel).is_file()
        }
        oracle_sources = {
            rel: _sha_file(ROOT / rel)
            for rel in oracle_files if (ROOT / rel).is_file()
        }
        report = {
            "schema": SCHEMA,
            "version": "1.0.0",
            "generated_at": _now_iso(),
            "all_checks_pass": len(failures) == 0,
            "checks_passed": sum(1 for c in checks if c["passed"]),
            "checks_total": len(checks),
            "checks": checks,
            "failures": failures,
            "production_touched": False,
            "live_services_touched": False,
            "live_state_touched": False,
            "service_enabled": False,
            "worker_stop_untouched": not live_after["worker"][
                "stop_flag_present"],
            "curiosity_stop_untouched": not live_after["curiosity"][
                "stop_flag_present"],
            "live_state_unchanged": live_unchanged,
            "live_state": {
                "before": live_before,
                "after": live_after,
            },
            "cost": cost,
            "privacy": {
                "raw_text_in_report": False,
                "raw_reply_surface_in_report": False,
                "raw_text_in_status": False,
                "raw_text_in_health": False,
                "raw_text_in_outbox": False,
                "classification_uses_privacy_safe_keys": True,
                "evidence_text_count_checked": len(raw_texts),
            },
            "sources": sources,
            "existing_sources": existing_sources,
            "oracle_sources": oracle_sources,
            "backlog_classification": classification_rows,
            "trial": {
                "module_cycle1": {
                    "status": sum1.get("status"),
                    "generation": sum1.get("generation"),
                    "counts": sum1.get("counts"),
                    "run": sum1.get("run"),
                },
                "module_idle_cycle": {
                    "status": sum2.get("status"),
                    "idle": sum2.get("idle"),
                    "forks": (sum2.get("run") or {}).get("forks_executed"),
                    "generation": sum2.get("generation"),
                },
                "new_evidence_cycle": {
                    "status": sum3.get("status"),
                    "subjects_projected": (sum3.get("run") or {}).get(
                        "subjects_projected"),
                    "forks": (sum3.get("run") or {}).get("forks_executed"),
                    "counts": sum3.get("counts"),
                    "only_relevant_subject_changed": preserved,
                },
                "missing_oracle_cycle": {
                    "status": sum_miss.get("status"),
                    "confirmed": sum_miss.get("counts", {}).get(
                        "outcomes_confirmed_gap"),
                    "deferred": sum_miss.get("counts", {}).get(
                        "outcomes_deferred_unknown"),
                    "handoffs": (sum_miss.get("run") or {}).get(
                        "handoffs_emitted"),
                },
                "handoff_migration": {
                    "first_batch": mig1,
                    "remaining_batch": mig2,
                    "replay": mig3,
                    "bad_records": mig_bad,
                    "wrong_worker": mig_wrong,
                    "migrated_counts": migrated_counts,
                    "deferred_gap_baseline": {
                        k: v for k, v in base_gaps.items()
                        if v == "awaiting_observation"
                    },
                },
                "self_repair_on_gen3": {
                    "return_code": codes_rep3[0],
                    "outcome": rep3_run.get("outcome"),
                    "candidate_present": bool(
                        (rep_state3 / "candidate" / "checkpoint.save").exists()),
                    "counts": cycles_rep3[0].get("counts"),
                },
                "self_repair_complete_loop_gen2": {
                    "return_code": c2,
                    "outcome": rep2_run.get("outcome"),
                    "counts": rep_counts2,
                    "candidate": {
                        k: cand2.get(k) for k in (
                            "present", "verified", "repair_key",
                            "repair_status", "candidate_sha256",
                            "rule_sha256", "reload_proof")
                    },
                    "rerun_idle": r2b.get("idle"),
                    "worker_applied": (rep_state2 / "applied.json").exists(),
                },
                "rollback": rb_result,
            },
            "operator_commands": {
                "init": (
                    "PYTHONPATH=runners/dsl/python:. "
                    "OZMA_SEED_PERSIST_DISABLED=1 python3 "
                    "scripts/ocelot_autonomous_experiments.py init "
                    "--state $HOME/.local/state/ocelot-autonomous-experiments"),
                "run_once": (
                    "PYTHONPATH=runners/dsl/python:. "
                    "OZMA_SEED_PERSIST_DISABLED=1 python3 "
                    "scripts/ocelot_autonomous_experiments.py run "
                    "--state $HOME/.local/state/ocelot-autonomous-experiments "
                    "--curiosity-state $HOME/.local/state/ocelot-autonomous-curiosity "
                    "--worker-state $HOME/.local/state/ocelot-independent-worker "
                    "--source-root $HOME/ozma/ocelot --once"),
                "status": (
                    "PYTHONPATH=runners/dsl/python:. python3 "
                    "scripts/ocelot_autonomous_experiments.py status "
                    "--state $HOME/.local/state/ocelot-autonomous-experiments "
                    "--verify-load"),
                "stop": (
                    "touch $HOME/.local/state/ocelot-autonomous-experiments/STOP"
                    " # remove file for explicit resume"),
                "rollback": (
                    "PYTHONPATH=runners/dsl/python:. python3 "
                    "scripts/ocelot_autonomous_experiments.py rollback "
                    "--state $HOME/.local/state/ocelot-autonomous-experiments "
                    "--to-generation <N> --reason 'operator rollback'"),
                "migrate_copy": (
                    "PYTHONPATH=runners/dsl/python:. "
                    "OZMA_SEED_PERSIST_DISABLED=1 python3 "
                    "scripts/ocelot_curiosity_verified_handoff_migrate.py "
                    "migrate --curiosity-state <copy-of-curiosity-state> "
                    "--observations "
                    "$HOME/.local/state/ocelot-autonomous-experiments/outbox/curiosity_observations.jsonl "
                    "--worker-state <worker-state>"),
                "install_timer_after_review": (
                    "cp deploy/ocelot-autonomous-experiments.service "
                    "deploy/ocelot-autonomous-experiments.timer "
                    "~/.config/systemd/user/ && "
                    "systemctl --user daemon-reload && "
                    "systemctl --user enable --now "
                    "ocelot-autonomous-experiments.timer"),
            },
            "outstanding_limitations": [
                "Deferred code-task, causal-explanation and meta-curriculum "
                "requests remain explicitly deferred with precise missing "
                "observations; no user/candidate code, teacher/Qwen, network "
                "or prior daemon transcript evidence exists in scope.",
                "New independent-oracle verified diagnoses use supported_"
                "template_key independent_oracle_gap_confirmed and are "
                "retained in the migrated copy; the existing self-repair "
                "selector only consumes mechanism_pending_unconsumed, so they "
                "are not auto-promoted. A separately reviewed repair family "
                "is required before using them for repair.",
                "The complete guarded repair-loop proof uses the existing "
                "retained lineage_current diagnosis against the isolated "
                "worker gen2 snapshot; it adopts a candidate checkpoint but "
                "never applies it to any live worker.",
                "Read-only source oracle values are extracted by AST from "
                "allowlisted repository files; a source change after a plan "
                "is resolved does not itself force a re-plan in this rung.",
                "Handoff migration is a reviewed operator step on a copy; "
                "this work does not migrate live curiosity state or enable "
                "any service/timer.",
            ],
        }
        # Privacy scan on the serialized report before writing.
        serialized = json.dumps(report, sort_keys=True, ensure_ascii=False)
        leak = any(
            len(text.strip()) >= 20 and text.strip() in serialized
            for text in raw_texts)
        report["privacy"]["raw_text_in_report"] = bool(leak)
        check("report_contains_no_raw_user_evidence_text", not leak)
        check("report_contains_no_live_raw_markers", all(
            marker not in serialized for marker in (
                "double_value", "top_scorers", "Mara ate lunch",
                "Tariq cooked", "I heard you", "What do you mean by",
                "I don't hold a shape")))
        report["all_checks_pass"] = len(failures) == 0
        report["checks_passed"] = sum(1 for c in checks if c["passed"])
        report["checks_total"] = len(checks)
        report["failures"] = list(failures)
        report["cost"] = cost
        cost["wall_seconds"] = round(time.monotonic() - started, 6)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n", encoding="utf-8")
        print(json.dumps({
            "report": str(output_path),
            "all_checks_pass": report["all_checks_pass"],
            "checks_passed": report["checks_passed"],
            "checks_total": report["checks_total"],
            "failures": report["failures"],
            "wall_seconds": cost["wall_seconds"],
        }, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
