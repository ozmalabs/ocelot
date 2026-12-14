"""Prune bulky artifacts from old, checkpoint-verified Qwen pilot batches.

Receipts, model-call journals, negotiations, run manifests and status logs are
retained. Only admission/candidate/episode graph snapshots are eligible, and
only for batches proven to be ancestors of the promoted learner checkpoint.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen


PROGRAM_STATUSES = {
    "verified_learning", "program_not_synthesized", "held_out_failed", "no_agreement",
}
LANGUAGE_STATUSES = {
    "verified_language_learning", "language_held_out_failed", "language_no_agreement",
}
GRAPH_ARTIFACT_NAMES = {"admission.graph", "candidate.graph", "episode.graph"}
JABBERWOCK_API = "http://127.0.0.1:8788"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _valid_journal(directory: Path) -> bool:
    journal = directory / "model-calls.jsonl"
    if not journal.is_file():
        return True
    calls = []
    for line in journal.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("status") == "dispatched":
            calls.append(event.get("call"))
    return len(calls) <= 3 and calls == list(range(1, len(calls) + 1))


def batch_tip(run: Path) -> tuple[Path | None, str | None]:
    """Return the final receipt-verified checkpoint and its digest, if any."""
    manifest_path = run / "run.json"
    if not manifest_path.is_file():
        return None, None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    parent = manifest.get("initial_checkpoint_sha256")
    latest = None
    for episode in sorted(run.glob("episode-[0-9][0-9][0-9]")):
        receipt_path, checkpoint = episode / "receipt.json", episode / "episode.graph"
        if not receipt_path.is_file() or not checkpoint.is_file():
            break
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (receipt.get("status") not in PROGRAM_STATUSES
                or receipt.get("parent_sha256") != parent
                or not _valid_journal(episode)):
            break
        expected = receipt.get("checkpoint_sha256")
        if not expected or digest(checkpoint) != expected:
            raise ValueError(f"program checkpoint integrity mismatch: {episode}")
        latest, parent = checkpoint, expected

    language = run / "language-000"
    receipt_path, checkpoint = language / "receipt.json", language / "episode.graph"
    if receipt_path.is_file() and checkpoint.is_file():
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (receipt.get("status") in LANGUAGE_STATUSES
                and receipt.get("parent_sha256") == parent
                and _valid_journal(language)):
            expected = receipt.get("checkpoint_sha256")
            if not expected or digest(checkpoint) != expected:
                raise ValueError(f"language checkpoint integrity mismatch: {language}")
            latest, parent = checkpoint, expected
    if latest is None:
        return None, None
    return latest, parent


def verified_intermediates(run: Path) -> list[Path]:
    """List admission/candidate snapshots superseded by verified episode graphs."""
    manifest_path = run / "run.json"
    if not manifest_path.is_file():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    parent = manifest.get("initial_checkpoint_sha256")
    removable = []
    for episode in sorted(run.glob("episode-[0-9][0-9][0-9]")):
        receipt_path, checkpoint = episode / "receipt.json", episode / "episode.graph"
        if not receipt_path.is_file() or not checkpoint.is_file():
            break
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (receipt.get("status") not in PROGRAM_STATUSES
                or receipt.get("parent_sha256") != parent
                or not _valid_journal(episode)):
            break
        expected = receipt.get("checkpoint_sha256")
        if not expected or digest(checkpoint) != expected:
            raise ValueError(f"program checkpoint integrity mismatch: {episode}")
        candidate = episode / "candidate.graph"
        candidate_digest = receipt.get("candidate_checkpoint_sha256")
        if candidate.is_file() and candidate_digest:
            if digest(candidate) != candidate_digest:
                raise ValueError(f"candidate checkpoint integrity mismatch: {episode}")
            removable.append(candidate)
        admission = episode / "admission.graph"
        if admission.is_file() and not admission.is_symlink():
            removable.append(admission)
        parent = expected

    language = run / "language-000"
    receipt_path, checkpoint = language / "receipt.json", language / "episode.graph"
    if receipt_path.is_file() and checkpoint.is_file():
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (receipt.get("status") in LANGUAGE_STATUSES
                and receipt.get("parent_sha256") == parent
                and _valid_journal(language)):
            expected = receipt.get("checkpoint_sha256")
            if not expected or digest(checkpoint) != expected:
                raise ValueError(f"language checkpoint integrity mismatch: {language}")
            admission = language / "admission.graph"
            if admission.is_file() and not admission.is_symlink():
                removable.append(admission)
    return removable


def prune(state: Path, *, keep_batches: int = 1, dry_run: bool = False) -> dict:
    runs_dir = state / "runs"
    runs = sorted(runs_dir.glob("batch-*"), key=lambda path: path.stat().st_mtime,
                  reverse=True)
    current = (state / "current").resolve() if (state / "current").is_symlink() else None
    learner = state / "learner.graph"
    if not learner.is_file():
        return {"pruned_files": 0, "bytes_reclaimed": 0,
                "reason": "promoted learner checkpoint is missing"}
    current_hash = digest(learner)
    tips: dict[str, Path] = {}
    invalid: dict[str, str] = {}
    for run in runs:
        try:
            _checkpoint, tip = batch_tip(run)
            if tip:
                tips[tip] = run
        except Exception as exc:  # an unverified run is never a pruning basis
            invalid[run.name] = f"{type(exc).__name__}: {exc}"

    ancestors: set[Path] = set()
    cursor = current_hash
    while cursor in tips:
        run = tips[cursor]
        if run in ancestors:
            break
        ancestors.add(run)
        manifest = json.loads((run / "run.json").read_text(encoding="utf-8"))
        cursor = manifest.get("initial_checkpoint_sha256")
        if not cursor:
            break

    retained = set(runs[:keep_batches])
    if current is not None:
        retained.add(current)
    eligible = [run for run in ancestors
                if run not in retained and run.name not in invalid]
    removed, reclaimed, pruned_batches = [], 0, []
    intermediate_graphs = []
    for run in runs:
        try:
            if batch_tip(run)[0] is not None:
                intermediate_graphs.extend(verified_intermediates(run))
        except Exception as exc:  # integrity errors leave the whole run untouched
            invalid[run.name] = f"{type(exc).__name__}: {exc}"
    for path in intermediate_graphs:
        if path.is_symlink() or not path.is_file():
            continue
        size = path.stat().st_size
        reclaimed += size
        if not dry_run:
            path.unlink()
            removed.append(str(path))
    for run in eligible:
        files = [path for path in run.rglob("*")
                 if path.is_file() and path.name in GRAPH_ARTIFACT_NAMES]
        if not files:
            continue
        if not dry_run:
            for path in files:
                size = path.stat().st_size
                path.unlink()
                reclaimed += size
                removed.append(str(path))
        else:
            reclaimed += sum(path.stat().st_size for path in files)
            removed.extend(str(path) for path in files)
        pruned_batches.append(run.name)
    # Early pilot batches often contain an admission checkpoint but no episode
    # receipt: the worker died before negotiation or candidate creation. Such
    # an admission graph is an uncommitted copy, not part of learner lineage.
    # Preserve the manifest, logs, negotiations and any receipt; remove only
    # this large duplicate graph after excluding current/recent/ancestor runs.
    stale_admissions = []
    for run in runs:
        if (run in ancestors or run in retained or run == current
                or run.name in invalid):
            continue
        for episode in run.glob("episode-[0-9][0-9][0-9]"):
            admission = episode / "admission.graph"
            if (not admission.is_file() or admission.is_symlink()
                    or (episode / "receipt.json").exists()):
                continue
            size = admission.stat().st_size
            stale_admissions.append(admission)
            reclaimed += size
            if not dry_run:
                admission.unlink()
    return {
        "dry_run": dry_run, "keep_batches": keep_batches,
        "pruned_batches": sorted(pruned_batches), "pruned_files": len(removed),
        "bytes_reclaimed": reclaimed,
        "stale_uncommitted_admission_graphs": len(stale_admissions),
        "unverified_runs_left_untouched": invalid,
        "non_ancestor_runs_left_untouched": sorted(
            run.name for run in runs if run not in ancestors and run not in retained),
    }


def _graph_experiments() -> list[dict]:
    """Read experiment status from Jabberwock's graph before pruning anything."""
    rows = []
    offset, page_size = 0, 1000
    total = None
    while total is None or offset < total:
        query = urlencode({"type": "Experiment", "offset": offset,
                           "limit": page_size})
        with urlopen(f"{JABBERWOCK_API}/api/debug/graph/nodes?{query}",
                     timeout=15) as response:
            payload = json.load(response)
        if not payload.get("ok") or not isinstance(payload.get("nodes"), list):
            raise RuntimeError("Jabberwock experiment graph is unavailable")
        total = int(payload.get("total", 0))
        rows.extend(payload["nodes"])
        if not payload["nodes"]:
            break
        offset += len(payload["nodes"])
    return rows


def _pid_alive(value: object) -> bool:
    try:
        pid = int(value or 0)
        if pid <= 0:
            return False
        os.kill(pid, 0)
        return True
    except (TypeError, ValueError, ProcessLookupError):
        return False
    except PermissionError:
        return True


def prune_experiment_parent_snapshots(
        runs_dir: Path, *, keep_snapshots: int = 8,
        dry_run: bool = False) -> dict:
    """Bound full Jabberwock experiment snapshots while preserving evidence.

    Only terminal, result-bearing direct experiment runs are eligible. Their
    result, delta, trace, graph lineage, checkpoints, and pilot-lineage files
    remain intact; a hash and size receipt is written before an old duplicate
    parent snapshot is removed. Active and incomplete runs are never pruned.
    """
    if keep_snapshots < 1:
        raise ValueError("keep_snapshots must be at least one")
    root = runs_dir.resolve(strict=True)
    experiments = _graph_experiments()
    eligible = []
    active_snapshots = []
    for node in experiments:
        try:
            experiment_id = int(node["id"])
            attrs = node.get("attrs") or {}
            run_dir = Path(str(attrs.get("run_dir") or "")).resolve(strict=True)
        except (KeyError, OSError, TypeError, ValueError):
            continue
        if (run_dir.parent != root
                or not run_dir.name.startswith(f"{experiment_id}-")):
            continue
        snapshot = run_dir / "parent_snapshot.json"
        if not snapshot.is_file() or snapshot.is_symlink():
            continue
        if attrs.get("status") not in {"done", "failed"} or _pid_alive(
                attrs.get("child_pid")):
            active_snapshots.append(snapshot)
            continue
        result_path = run_dir / "result.json"
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            # A terminal graph node without its child receipt is not proven
            # complete, so retain the parent needed for recovery.
            active_snapshots.append(snapshot)
            continue
        if result.get("status") not in {"done", "failed"}:
            active_snapshots.append(snapshot)
            continue
        eligible.append((experiment_id, snapshot, attrs.get("status")))

    eligible.sort(key=lambda row: row[0], reverse=True)
    retained = eligible[:keep_snapshots]
    removable = eligible[keep_snapshots:]
    removed, reclaimed = [], 0
    for experiment_id, snapshot, status in removable:
        record = snapshot.with_name("snapshot-retention.json")
        if record.exists():
            try:
                prior = json.loads(record.read_text(encoding="utf-8"))
                if (prior.get("experiment_id") != experiment_id
                        or prior.get("sha256") != digest(snapshot)):
                    continue
            except (OSError, ValueError, TypeError):
                continue
            size = snapshot.stat().st_size
            if not dry_run:
                snapshot.unlink()
                removed.append(str(snapshot))
            reclaimed += size
            continue
        size = snapshot.stat().st_size
        digest_value = digest(snapshot)
        receipt = {
            "experiment_id": experiment_id,
            "graph_status": status,
            "artifact": snapshot.name,
            "sha256": digest_value,
            "bytes": size,
            "retained_at": datetime.now(timezone.utc).isoformat(),
            "reason": "bounded_experiment_snapshot_retention",
            "preserved": ["result.json", "delta.json", "trace.jsonl",
                          "Experiment graph lineage", "production checkpoints",
                          "pilot-lineage"],
        }
        if not dry_run:
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=".snapshot-retention-", suffix=".tmp", dir=snapshot.parent)
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                    json.dump(receipt, stream, ensure_ascii=False, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary_name, record)
                snapshot.unlink()
                directory_fd = os.open(snapshot.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except Exception:
                try:
                    os.unlink(temporary_name)
                except OSError:
                    pass
                raise
            removed.append(str(snapshot))
        reclaimed += size
    return {
        "dry_run": dry_run,
        "keep_snapshots": keep_snapshots,
        "retained_full_snapshots": len(retained) + len(active_snapshots),
        "eligible_terminal_snapshots": len(eligible),
        "pruned_snapshots": len(removed),
        "bytes_reclaimed": reclaimed,
        "candidate_snapshots": [str(row[1]) for row in removable],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--keep-batches", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--experiment-runs-dir", type=Path)
    parser.add_argument("--keep-experiment-snapshots", type=int, default=8)
    args = parser.parse_args()
    if args.keep_batches < 1:
        parser.error("--keep-batches must be at least one")
    result = prune(args.state, keep_batches=args.keep_batches,
                   dry_run=args.dry_run)
    if args.experiment_runs_dir is not None:
        result["experiments"] = prune_experiment_parent_snapshots(
            args.experiment_runs_dir,
            keep_snapshots=args.keep_experiment_snapshots,
            dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
