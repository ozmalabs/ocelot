#!/usr/bin/env python3
"""Lossless profile-aware migration for the proposition-construction subsystem.

The live conversation checkpoint is the authority for profile state, live
rules, learned instruction constructions, concerns and every other node/edge.
Only the verified proposition-construction subsystem from the trained
isolated lineage is imported, plus the one supporting
DialogueRelationLearningPolicy gate it requires. The tool never copies the
minimal checkpoint's rules, seed state, sessions or unrelated messages.

Subcommands:
  characterize  write the frozen migration specification/hashes
  migrate       dry-run or apply the idempotent migration to an isolated copy
  install-live  (explicit promotion only) back up and atomically install a
                migrated snapshot next to the live checkpoints, preserving
                every existing snapshot; requires the STOP gate.
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LIVE_BACKUP = Path(
    "/home/matt/.local/state/jabberwock-local-qwen/backups/"
    "orchard-promotion-20261217/live-before-final-promotion.save")
TRAINED = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-trained.save"
STRICT_BOOTED = ROOT / "evaluation/reports/qwen_persistent_promoted_live_strict_booted_20261217.save"
DEFAULT_SPEC = ROOT / "data/curricula/qwen_persistent_profile_migration_spec_20261217.json"

SUBSYSTEM_TYPES = (
    "LearnedPropositionCommitmentConstruction",
    "PropositionConstructionDemonstration",
    "LearnedPropositionDiscourseModifier",
    "LearnedQuotedRepairConstruction",
    "QuotedRepairDemonstration",
    "PropositionConstructionPrediction",
    "PropositionConstructionCorrection",
)
# The live profile has no conversation_relation_learning seed; observe_turn
# gates on exactly one enabled policy node. It is the only supporting node
# required beyond the construction subsystem itself.
SUPPORT_TYPES = ("DialogueRelationLearningPolicy",)
ALL_SELECTED_TYPES = frozenset(SUBSYSTEM_TYPES + SUPPORT_TYPES)

LEARNED_INSTRUCTION_TYPE = "LearnedInstructionConstruction"
CONSTRUCTION_TYPES = (
    "LearnedPropositionCommitmentConstruction",
    "LearnedQuotedRepairConstruction",
)


class MigrationConflict(RuntimeError):
    """Raised before any write when an existing node/edge conflicts."""


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def canonical_attrs(node: dict) -> str:
    return canonical_json(node.get("attrs") or {})


def _node_identity(node: dict) -> tuple:
    """Stable natural identity for a subsystem node, independent of its id."""
    t = node["type"]
    a = node.get("attrs") or {}
    if t == "LearnedPropositionCommitmentConstruction":
        return (t, a.get("construction_key"), a.get("prefix_tokens_json"),
                a.get("suffix_tokens_json"), a.get("commitment"),
                a.get("commitment_source_anchor"),
                a.get("semantic_effect_json"))
    if t == "PropositionConstructionDemonstration":
        return (t, a.get("construction_key"), a.get("wrapped_utterance"),
                a.get("proposition"), a.get("commitment"),
                a.get("source_call_id"))
    if t == "LearnedPropositionDiscourseModifier":
        return (t, a.get("surface"), a.get("tokens_json"),
                a.get("semantic_effect_json"))
    if t == "LearnedQuotedRepairConstruction":
        return (t, a.get("construction_key"), a.get("alignment"))
    if t == "QuotedRepairDemonstration":
        return (t, a.get("prior_quote"), a.get("repair_utterance"),
                a.get("revised_claim"))
    if t == "PropositionConstructionPrediction":
        return (t, a.get("utterance"), a.get("predicted_commitment"),
                a.get("predictor"))
    if t == "PropositionConstructionCorrection":
        return (t, a.get("source_call_id"), a.get("corrected_commitment"),
                a.get("status"))
    if t == "DialogueRelationLearningPolicy":
        return (t, a.get("name"))
    return (t, canonical_attrs(node))


def _rule_name_counts(data: dict) -> collections.Counter:
    return collections.Counter(
        str(rule.get("name")) for rule in data.get("rules", [])
        if isinstance(rule, dict))


def _rule_digest(data: dict) -> str:
    return sha_bytes(canonical_json(data.get("rules", [])).encode())


def _profile_summary(data: dict) -> dict:
    ps = data.get("conversation_seed_profile_state") or {}
    return {
        "has_profile_state": bool(ps),
        "profile_sha256": sha_bytes(canonical_json(ps).encode()),
        "loaded_seed_count": len(ps.get("loaded_seed_ids", []) or []),
        "loaded_seed_ids_sha256": sha_bytes(canonical_json(sorted(
            map(str, ps.get("loaded_seed_ids", []) or []))).encode()),
        "incremental_content_loading": ps.get("incremental_content_loading"),
        "seed_dir": ps.get("seed_dir"),
    }


def summarize(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    nodes = data["graph"]["nodes"]
    edges = data["graph"]["edges"]
    type_counts = collections.Counter(n["type"] for n in nodes)
    rules = data.get("rules", [])
    name_counts = _rule_name_counts(data)
    concerns = collections.Counter(
        n.get("attrs", {}).get("kind") for n in nodes
        if n["type"] in ("SelfConcern", "StandingConcern"))
    teacher = collections.Counter(
        n.get("attrs", {}).get("status") for n in nodes
        if n["type"] == "TeacherRequest")
    learned_instructions = []
    for node in nodes:
        if node["type"] != LEARNED_INSTRUCTION_TYPE:
            continue
        a = node.get("attrs", {})
        learned_instructions.append({
            "id": node["id"],
            "construction_key": a.get("construction_key"),
            "status": a.get("status"),
            "source_call_id": a.get("source_call_id"),
            "attrs_sha256": sha_bytes(canonical_attrs(node).encode()),
        })
    subsystem = {}
    for t in ALL_SELECTED_TYPES:
        rows = [n for n in nodes if n["type"] == t]
        subsystem[t] = {
            "count": len(rows),
            "keys": sorted(
                str(_node_identity(n)) for n in rows)[:40] if len(rows) <= 40 else None,
            "attrs_sha256": sha_bytes(canonical_json(
                sorted((n["id"], canonical_attrs(n)) for n in rows)).encode()),
        }
    key_ops = {}
    for node in nodes:
        if node["type"] in CONSTRUCTION_TYPES:
            a = node.get("attrs", {})
            key = str(a.get("construction_key") or "")
            if key in {"POSSESSIVE_CERTAINTY", "PRONOUN_INHERITED_REPORT",
                       "QUOTED_SAME_SPEAKER_REPAIR"}:
                key_ops[key] = {"id": node["id"], "type": node["type"],
                                "status": a.get("status")}
    return {
        "path": str(path),
        "size_bytes": Path(path).stat().st_size,
        "sha256": sha_file(path),
        "keys": sorted(data.keys()),
        "agent_id": data.get("agent"),
        "next_id": data["graph"].get("next_id"),
        "node_count": len(nodes),
        "edge_count": len(edges),
        "max_node_id": max((n["id"] for n in nodes), default=-1),
        "rules_total": len(rules),
        "rules_active": sum(bool(r.get("active", True)) for r in rules
                            if isinstance(r, dict)),
        "rule_unique_names": len(name_counts),
        "rule_duplicate_name_groups": sum(1 for v in name_counts.values() if v > 1),
        "rules_sha256": _rule_digest(data),
        "profile_state": _profile_summary(data),
        "seeds": {
            "seed_nodes": type_counts.get("Seed", 0),
            "seed_summary_nodes": type_counts.get("SeedSummary", 0),
            "daemon_profile_nodes": type_counts.get("DaemonSeedProfile", 0),
        },
        "selected_type_counts": {t: type_counts.get(t, 0)
                                 for t in ALL_SELECTED_TYPES},
        "subsystem": subsystem,
        "key_operations": key_ops,
        "learned_instruction_constructions": {
            "count": len(learned_instructions),
            "rows": learned_instructions,
        },
        "concerns": {
            "self_concern": type_counts.get("SelfConcern", 0),
            "standing_concern": type_counts.get("StandingConcern", 0),
            "kinds": dict(sorted(concerns.items())),
        },
        "teacher_requests": {
            "count": type_counts.get("TeacherRequest", 0),
            "statuses": dict(sorted(teacher.items())),
        },
        "other_key_counts": {
            "Proposition": type_counts.get("Proposition", 0),
            "PropositionArgument": type_counts.get("PropositionArgument", 0),
            "PropositionEvidence": type_counts.get("PropositionEvidence", 0),
            "PersistentConversationSession": type_counts.get(
                "PersistentConversationSession", 0),
        },
        "rules_drl_present": sorted(
            name for name in name_counts if str(name).startswith("drl_")),
    }


def _plan_migration(live: dict, trained: dict) -> dict:
    live_nodes = live["graph"]["nodes"]
    trained_nodes = trained["graph"]["nodes"]
    live_edges = live["graph"]["edges"]
    trained_edges = trained["graph"]["edges"]
    live_by_type = collections.defaultdict(list)
    for node in live_nodes:
        if node["type"] in ALL_SELECTED_TYPES:
            live_by_type[node["type"]].append(node)
    live_index = collections.defaultdict(list)
    for node in live_nodes:
        if node["type"] in ALL_SELECTED_TYPES:
            live_index[_node_identity(node)].append(node)

    selected = sorted(
        (n for n in trained_nodes if n["type"] in ALL_SELECTED_TYPES),
        key=lambda n: int(n["id"]))
    if not selected:
        raise MigrationConflict("trained checkpoint has no selected subsystem nodes")
    conflicts = []
    old_to_live = {}
    new_nodes = []
    skipped_nodes = []
    live_next = int(live["graph"].get("next_id") or 0)
    max_live_id = max((int(n["id"]) for n in live_nodes), default=-1)
    next_id = max(live_next, max_live_id + 1)
    for node in selected:
        identity = _node_identity(node)
        matches = live_index.get(identity, [])
        if len(matches) > 1:
            conflicts.append({
                "kind": "duplicate_existing_identity",
                "identity": str(identity),
                "live_ids": [m["id"] for m in matches],
            })
            continue
        if matches:
            existing = matches[0]
            if canonical_attrs(existing) != canonical_attrs(node):
                conflicts.append({
                    "kind": "attribute_conflict",
                    "identity": str(identity),
                    "live_id": existing["id"],
                    "trained_id": node["id"],
                    "live_attrs_sha256": sha_bytes(
                        canonical_attrs(existing).encode()),
                    "trained_attrs_sha256": sha_bytes(
                        canonical_attrs(node).encode()),
                })
                continue
            old_to_live[int(node["id"])] = int(existing["id"])
            skipped_nodes.append({"trained_id": node["id"],
                                  "live_id": existing["id"],
                                  "type": node["type"]})
        else:
            new_id = next_id
            next_id += 1
            cloned = copy.deepcopy(node)
            cloned["id"] = new_id
            new_nodes.append(cloned)
            old_to_live[int(node["id"])] = int(new_id)

    if conflicts:
        raise MigrationConflict(canonical_json(conflicts))

    trained_agent = int(trained["agent"])
    live_agent = int(live["agent"])
    existing_edge_keys = {
        (int(e["src"]), str(e["type"]), int(e["tgt"])): e
        for e in live_edges
    }
    new_edges = []
    skipped_edges = []
    dropped_external = collections.Counter()
    seen_new_edges = set()
    for edge in trained_edges:
        src, tgt = int(edge["src"]), int(edge["tgt"])
        src_selected = src in old_to_live
        tgt_selected = tgt in old_to_live
        if not (src_selected or tgt_selected):
            # Edges unrelated to the imported subsystem are not part of the
            # migration at all (do not count them as dropped).
            continue
        src_agent = src == trained_agent
        tgt_agent = tgt == trained_agent
        mapped_src = (old_to_live[src] if src_selected
                      else (live_agent if src_agent else None))
        mapped_tgt = (old_to_live[tgt] if tgt_selected
                      else (live_agent if tgt_agent else None))
        if mapped_src is None or mapped_tgt is None:
            # The only external endpoint in the trained lineage is historical
            # Message evidence (ordinary-experience trace). It is not read by
            # the construction matcher or correction/consolidation runtime, and
            # importing isolated training messages would pollute live memory.
            dropped_external[str(edge.get("type"))] += 1
            continue
        mapped = copy.deepcopy(edge)
        mapped["src"] = mapped_src
        mapped["tgt"] = mapped_tgt
        key = (int(mapped["src"]), str(mapped["type"]), int(mapped["tgt"]))
        if key in existing_edge_keys:
            existing = existing_edge_keys[key]
            if canonical_attrs(existing) != canonical_attrs(mapped) or (
                    existing.get("attrs") or {}) != (mapped.get("attrs") or {}):
                conflicts.append({
                    "kind": "edge_attribute_conflict",
                    "edge": list(key),
                    "live_attrs": existing.get("attrs") or {},
                    "trained_attrs": mapped.get("attrs") or {},
                })
            else:
                skipped_edges.append(key)
            continue
        if key in seen_new_edges:
            skipped_edges.append(key)
            continue
        seen_new_edges.add(key)
        new_edges.append(mapped)

    if conflicts:
        raise MigrationConflict(canonical_json(conflicts))
    return {
        "live_agent_id": live_agent,
        "trained_agent_id": trained_agent,
        "selected_trained_nodes": len(selected),
        "old_to_live": old_to_live,
        "new_nodes": new_nodes,
        "skipped_nodes": skipped_nodes,
        "new_edges": new_edges,
        "skipped_edges": skipped_edges,
        "dropped_external_edges": dict(dropped_external),
        "next_id": next_id,
        "conflicts": conflicts,
        "live_subsystem_before": {t: len(live_by_type.get(t, []))
                                  for t in ALL_SELECTED_TYPES},
    }


def _apply_plan(live: dict, plan: dict) -> dict:
    updated = copy.deepcopy(live)
    updated["graph"]["nodes"].extend(copy.deepcopy(plan["new_nodes"]))
    updated["graph"]["edges"].extend(copy.deepcopy(plan["new_edges"]))
    if plan["new_nodes"] or plan["new_edges"]:
        updated["graph"]["next_id"] = plan["next_id"]
    return updated


def _semantic_digest(data: dict) -> dict:
    """Stable digest of every persisted field (not JSON formatting)."""
    graph = data.get("graph", {})
    return {
        "agent": data.get("agent"),
        "next_id": graph.get("next_id"),
        "nodes_sha256": sha_bytes(canonical_json(
            sorted((int(n["id"]), canonical_json(n)) for n in graph["nodes"])
        ).encode()),
        "edges_sha256": sha_bytes(canonical_json(
            sorted(
                (int(e["src"]), str(e["type"]), int(e["tgt"]),
                 canonical_json(e.get("attrs") or {}))
                for e in graph["edges"])
        ).encode()),
        "rules_sha256": _rule_digest(data),
        "profile_sha256": _profile_summary(data)["profile_sha256"],
        "other_keys": {k: hashlib.sha256(
            canonical_json(data.get(k)).encode()).hexdigest()
            for k in sorted(data.keys())
            if k not in {"graph", "rules"}},
    }


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".tmp.",
                                     dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def migrate(live_path: Path, trained_path: Path, output: Path, *,
            report_path: Path | None = None, dry_run: bool = False,
            backup_dir: Path | None = None, allow_overwrite: bool = False) -> dict:
    live_path = Path(live_path)
    trained_path = Path(trained_path)
    output = Path(output)
    if output.exists() and not dry_run and not allow_overwrite:
        raise FileExistsError(output)
    live = json.loads(live_path.read_text(encoding="utf-8"))
    trained = json.loads(trained_path.read_text(encoding="utf-8"))
    live_rules_before = _rule_digest(live)
    live_profile_before = _profile_summary(live)
    live_instr_before = _learned_instruction_fingerprint(live)
    live_concerns_before = _concerns_fingerprint(live)
    live_graph_before = _graph_core_fingerprint(live)
    plan = _plan_migration(live, trained)
    updated = _apply_plan(live, plan)
    if _rule_digest(updated) != live_rules_before:
        raise MigrationConflict("internal_error: live rules changed")
    if _profile_summary(updated) != live_profile_before:
        raise MigrationConflict("internal_error: live profile state changed")
    if _learned_instruction_fingerprint(updated) != live_instr_before:
        raise MigrationConflict("internal_error: live instruction state changed")
    if _concerns_fingerprint(updated) != live_concerns_before:
        raise MigrationConflict("internal_error: live concerns changed")
    changed = bool(plan["new_nodes"] or plan["new_edges"])
    backup = None
    if not dry_run and changed and backup_dir is not None:
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / (
            f"{live_path.stem}.pre-migration-{utc_stamp()}.save")
        shutil.copy2(live_path, backup)
        if sha_file(backup) != sha_file(live_path):
            raise RuntimeError(f"backup hash mismatch: {backup}")
    if not dry_run:
        if changed:
            _write_json_atomic(output, updated)
        elif output.resolve() != live_path.resolve():
            # Byte-copy on an idempotent second run preserves exact identity.
            output.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(prefix=output.name + ".tmp.",
                                             dir=str(output.parent))
            os.close(fd)
            try:
                shutil.copy2(live_path, temp_name)
                os.chmod(temp_name, 0o600)
                os.replace(temp_name, output)
            except Exception:
                try:
                    os.unlink(temp_name)
                except FileNotFoundError:
                    pass
                raise
    after_digest = _semantic_digest(updated) if changed else _semantic_digest(live)
    before_digest = _semantic_digest(live)
    report = {
        "schema": "qwen_persistent_profile_migration.v1",
        "status": "dry_run" if dry_run else "completed",
        "live_checkpoint": str(live_path),
        "live_checkpoint_sha256": sha_file(live_path),
        "trained_checkpoint": str(trained_path),
        "trained_checkpoint_sha256": sha_file(trained_path),
        "output_checkpoint": None if dry_run else str(output),
        "output_checkpoint_sha256": (
            None if dry_run or not output.exists() else sha_file(output)),
        "dry_run": dry_run,
        "changed": changed,
        "backup_path": str(backup) if backup else None,
        "backup_sha256": sha_file(backup) if backup else None,
        "live_rules_before_sha256": live_rules_before,
        "live_rules_after_sha256": _rule_digest(updated),
        "live_rules_preserved": _rule_digest(updated) == live_rules_before,
        "live_rule_count": len(live.get("rules", [])),
        "live_profile_state_before": live_profile_before,
        "live_profile_state_after": _profile_summary(updated),
        "live_profile_preserved": _profile_summary(updated) == live_profile_before,
        "live_learned_instruction_before": live_instr_before,
        "live_learned_instruction_after": _learned_instruction_fingerprint(updated),
        "live_learned_instruction_preserved": (
            _learned_instruction_fingerprint(updated) == live_instr_before),
        "live_concerns_before": live_concerns_before,
        "live_concerns_after": _concerns_fingerprint(updated),
        "live_concerns_preserved": (
            _concerns_fingerprint(updated) == live_concerns_before),
        "live_existing_graph_core_before": live_graph_before,
        "live_existing_graph_core_preserved": _graph_core_preserved(
            live, updated),
        "selected_trained_nodes": plan["selected_trained_nodes"],
        "nodes_added": len(plan["new_nodes"]),
        "nodes_skipped_existing": len(plan["skipped_nodes"]),
        "nodes_added_by_type": dict(collections.Counter(
            n["type"] for n in plan["new_nodes"])),
        "edges_added": len(plan["new_edges"]),
        "edges_skipped_existing": len(plan["skipped_edges"]),
        "edges_added_by_type": dict(collections.Counter(
            e["type"] for e in plan["new_edges"])),
        "dropped_external_edges": plan["dropped_external_edges"],
        "dropped_external_edges_total": sum(
            plan["dropped_external_edges"].values()),
        "conflicts": plan["conflicts"],
        "live_subsystem_before": plan["live_subsystem_before"],
        "live_subsystem_after": _selected_counts(updated),
        "next_id_before": live["graph"].get("next_id"),
        "next_id_after": updated["graph"].get("next_id"),
        "semantic_digest_before": before_digest,
        "semantic_digest_after": after_digest,
        "semantic_unchanged": before_digest == after_digest,
        "rules_sha256_unchanged": live_rules_before == _rule_digest(updated),
        "trained_rules_copied": 0,
        "notes": [
            "Live rules, seed/profile state, concerns and learned instruction "
            "constructions are never modified.",
            "Historical Message edges from the isolated training lineage are "
            "not imported; the matcher and correction runtime do not read them.",
        ],
    }
    if report_path is not None:
        report_path = Path(report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def _selected_counts(data: dict) -> dict:
    c = collections.Counter(n["type"] for n in data["graph"]["nodes"]
                            if n["type"] in ALL_SELECTED_TYPES)
    return {t: c.get(t, 0) for t in ALL_SELECTED_TYPES}


def _learned_instruction_fingerprint(data: dict) -> dict:
    rows = []
    for node in data["graph"]["nodes"]:
        if node["type"] != LEARNED_INSTRUCTION_TYPE:
            continue
        rows.append({"id": node["id"], "attrs_sha256": sha_bytes(
            canonical_attrs(node).encode())})
    rows.sort(key=lambda row: (row["id"], row["attrs_sha256"]))
    return {"count": len(rows), "sha256": sha_bytes(
        canonical_json(rows).encode())}


def _concerns_fingerprint(data: dict) -> dict:
    rows = []
    for node in data["graph"]["nodes"]:
        if node["type"] not in ("SelfConcern", "StandingConcern"):
            continue
        rows.append({"id": node["id"], "type": node["type"],
                     "attrs_sha256": sha_bytes(canonical_attrs(node).encode())})
    rows.sort(key=lambda row: (row["id"], row["type"], row["attrs_sha256"]))
    return {
        "self": sum(1 for r in rows if r["type"] == "SelfConcern"),
        "standing": sum(1 for r in rows if r["type"] == "StandingConcern"),
        "sha256": sha_bytes(canonical_json(rows).encode()),
    }


def _graph_core_fingerprint(data: dict) -> dict:
    """Fingerprint everything in the live graph except added selected nodes."""
    rows = []
    for node in data["graph"]["nodes"]:
        if node["type"] in ALL_SELECTED_TYPES:
            continue
        rows.append((int(node["id"]), canonical_json(node)))
    rows.sort()
    return {"nodes_sha256": sha_bytes(canonical_json(rows).encode()),
            "node_count": len(rows)}


def _graph_core_preserved(before: dict, after: dict) -> bool:
    return _graph_core_fingerprint(before) == _graph_core_fingerprint(after)


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")


def idempotency_check(first_output: Path, trained_path: Path,
                      second_output: Path, report_path: Path | None = None) -> dict:
    report = migrate(first_output, trained_path, second_output,
                     report_path=report_path, dry_run=False)
    ok = (report["nodes_added"] == 0 and report["edges_added"] == 0
          and not report["changed"] and report["semantic_unchanged"]
          and report["rules_sha256_unchanged"])
    report["idempotent_second_run"] = ok
    if not ok:
        raise RuntimeError("migration is not idempotent: " + canonical_json(
            {k: report[k] for k in ("nodes_added", "edges_added", "changed")}))
    return report


def characterize(live_path: Path, trained_path: Path, strict_booted_path: Path,
                 output: Path | None = None) -> dict:
    live_summary = summarize(live_path)
    trained_summary = summarize(trained_path)
    booted_summary = summarize(strict_booted_path)
    # compatibility/no-forbidden-copy facts
    live = json.loads(live_path.read_text())
    trained = json.loads(trained_path.read_text())
    plan = _plan_migration(live, trained)
    spec = {
        "schema": "qwen_persistent_profile_migration_spec.v1",
        "status": "frozen_characterization",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "lineages": {
            "live_pre_promotion_backup": live_summary,
            "trained_569": trained_summary,
            "strict_booted_614": booted_summary,
        },
        "difference_analysis": {
            "live_is_authority": {
                "why": "live pre-promotion backup is the 138-seed full conversation "
                       "profile with 1145 rules (1075 active), 7 learned instruction "
                       "constructions, 915 SelfConcern / 708 StandingConcern nodes; "
                       "the minimal trained lineage must never replace it.",
                "live_rule_count": live_summary["rules_total"],
                "trained_rule_count": trained_summary["rules_total"],
                "strict_booted_rule_count": booted_summary["rules_total"],
                "strict_booted_added_rules": (
                    booted_summary["rules_total"] - trained_summary["rules_total"]),
                "do_not_copy_from_trained": [
                    "rules (569-rule minimal lineage)",
                    "Seed/SeedSummary/DaemonSeedProfile profile state",
                    "PersistentConversationSession training/probe sessions",
                    "historical Proposition/PropositionArgument/PropositionEvidence "
                    "training probes not referenced by construction matching",
                    "historical Message nodes/evidence edges from isolated training",
                ],
                "why_live_has_no_policy": (
                    "live profile loaded 138 seeds but not the "
                    "conversation_relation_learning seed; observe_turn requires "
                    "exactly one enabled DialogueRelationLearningPolicy"),
            },
            "required_supporting_nodes": list(SUPPORT_TYPES),
            "required_subsystem_node_types": list(SUBSYSTEM_TYPES),
            "required_construction_keys": [
                "POSSESSIVE_CERTAINTY",
                "PRONOUN_INHERITED_REPORT",
                "QUOTED_SAME_SPEAKER_REPAIR",
            ],
            "planned_node_import_count": len(plan["new_nodes"]),
            "planned_edge_import_count": len(plan["new_edges"]),
            "planned_dropped_external_edges": plan["dropped_external_edges"],
            "planned_added_by_type": dict(collections.Counter(
                n["type"] for n in plan["new_nodes"])),
            "external_message_edge_policy": (
                "drop only historical Message evidence edges from the trained "
                "lineage; they are not read by construction matching or "
                "correction/consolidation runtime and would pollute live memory"),
            "conflict_rules": [
                "same natural identity (type + construction/key fields) in live "
                "with different attrs => loud conflict, no write",
                "duplicate existing live identities for one trained node => "
                "loud conflict, no write",
                "same edge triple (src,type,tgt) with different attrs => loud "
                "conflict, no write",
                "never modify or re-order live rules; live rules SHA must be "
                "identical before/after",
                "never modify live seed/profile state, concerns, or learned "
                "instruction constructions",
                "dry-run must change nothing; second run on migrated output must "
                "add 0 nodes and 0 edges and preserve semantic digest",
            ],
        },
        "frozen_hashes": {
            "live_pre_promotion_backup": live_summary["sha256"],
            "trained_569": trained_summary["sha256"],
            "strict_booted_614": booted_summary["sha256"],
            "live_rules_sha256": live_summary["rules_sha256"],
            "trained_rules_sha256": trained_summary["rules_sha256"],
            "strict_booted_rules_sha256": booted_summary["rules_sha256"],
            "live_profile_sha256": live_summary["profile_state"]["profile_sha256"],
            "trained_profile_sha256": trained_summary["profile_state"]["profile_sha256"],
        },
        "acceptance_targets": {
            "live_rule_count_preserved": live_summary["rules_total"],
            "profile_loaded_seed_count_preserved": live_summary[
                "profile_state"]["loaded_seed_count"],
            "learned_instruction_constructions_preserved": live_summary[
                "learned_instruction_constructions"]["count"],
            "self_concerns_preserved": live_summary["concerns"]["self_concern"],
            "standing_concerns_preserved": live_summary[
                "concerns"]["standing_concern"],
            "proposition_constructions_expected_after": 28,
            "quoted_repair_constructions_expected_after": 1,
            "baseline": "5/5 development + 5/5 held-out trained; 5/5 "
                        "no-teaching controls on both splits",
            "orchard": "8/8 observed arms; 7/7 fresh cases across five arms",
            "generalization": "9/9 across six arms",
            "dialogue_cycle": "retrieval 7/7; transfer 6/6; withdrawn control",
            "live_panel": ">=50/95; complete turns >=8/14; sub-asks >=32/35; "
                          "mixed 0/4 no regression; no new no-response cases",
        },
    }
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    return spec


def install_live(migrated: Path, checkpoints_dir: Path, backup_dir: Path,
                 *, stop_marker: Path) -> dict:
    """Install an already validated migrated snapshot atomically.

    Preserves every existing checkpoint; creates a backup copy of the current
    newest checkpoint first; writes a new snapshot file and leaves all old
    snapshots intact (daemon boot chooses newest). On any error the newly
    written file is removed. Requires the STOP gate to be present.
    """
    if not Path(stop_marker).exists():
        raise RuntimeError(
            f"refusing live install: STOP gate missing at {stop_marker}")
    migrated = Path(migrated)
    checkpoints_dir = Path(checkpoints_dir)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    snapshots = sorted(
        (p for p in checkpoints_dir.glob("snapshot-*.save")),
        key=lambda p: p.stat().st_mtime)
    if not snapshots:
        raise RuntimeError("no existing live snapshot to back up")
    newest = snapshots[-1]
    backup = backup_dir / f"{newest.stem}.pre-install-{utc_stamp()}.save"
    shutil.copy2(newest, backup)
    if sha_file(backup) != sha_file(newest):
        raise RuntimeError("live backup verification failed")
    stamp = utc_stamp()
    target = checkpoints_dir / f"snapshot-{stamp}_migrated.save"
    if target.exists():
        raise FileExistsError(target)
    temp = checkpoints_dir / f".{target.name}.tmp"
    try:
        shutil.copy2(migrated, temp)
        if sha_file(temp) != sha_file(migrated):
            raise RuntimeError("migrated snapshot copy verification failed")
        os.chmod(temp, 0o600)
        os.replace(temp, target)
    except Exception:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        raise
    result = {
        "status": "installed",
        "previous_newest_snapshot": str(newest),
        "previous_newest_sha256": sha_file(newest),
        "backup_path": str(backup),
        "backup_sha256": sha_file(backup),
        "installed_snapshot": str(target),
        "installed_sha256": sha_file(target),
        "stop_marker_present": True,
        "checkpoints_preserved": len(snapshots) + 1,
    }
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / f"install-{stamp}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("characterize")
    c.add_argument("--live", type=Path, default=LIVE_BACKUP)
    c.add_argument("--trained", type=Path, default=TRAINED)
    c.add_argument("--strict-booted", type=Path, default=STRICT_BOOTED)
    c.add_argument("--output", type=Path, default=DEFAULT_SPEC)
    m = sub.add_parser("migrate")
    m.add_argument("--live", type=Path, required=True)
    m.add_argument("--trained", type=Path, default=TRAINED)
    m.add_argument("--output", type=Path, required=True)
    m.add_argument("--report", type=Path)
    m.add_argument("--dry-run", action="store_true")
    m.add_argument("--backup-dir", type=Path)
    m.add_argument("--allow-overwrite", action="store_true")
    m.add_argument("--idempotency-output", type=Path)
    m.add_argument("--idempotency-report", type=Path)
    i = sub.add_parser("install-live")
    i.add_argument("--migrated", type=Path, required=True)
    i.add_argument("--checkpoints-dir", type=Path, required=True)
    i.add_argument("--backup-dir", type=Path, required=True)
    i.add_argument("--stop-marker", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "characterize":
            result = characterize(args.live, args.trained, args.strict_booted,
                                  args.output)
        elif args.command == "migrate":
            result = migrate(args.live, args.trained, args.output,
                             report_path=args.report, dry_run=args.dry_run,
                             backup_dir=args.backup_dir,
                             allow_overwrite=args.allow_overwrite)
            if args.idempotency_output:
                result["idempotency"] = idempotency_check(
                    args.output, args.trained, args.idempotency_output,
                    args.idempotency_report)
                if args.report:
                    Path(args.report).write_text(
                        json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        else:
            result = install_live(args.migrated, args.checkpoints_dir,
                                  args.backup_dir,
                                  stop_marker=args.stop_marker)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except MigrationConflict as exc:
        print(json.dumps({"status": "conflict", "error": str(exc)},
                         ensure_ascii=False), file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "error", "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
