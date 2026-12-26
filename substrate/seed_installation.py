"""Shared installation bookkeeping for the native and encyclopedic loaders.

The source fingerprint identifies the requested data. A graph edge ties the
receipt to its agent. Neither a catalogue entry nor a bare SeedSummary proves
that the native loader accepted any content.
"""
from __future__ import annotations

import hashlib
import json

from substrate_rs import NodeID


def fingerprint(manifest: dict, *, local_subset=None) -> str:
    """Bind the installed data while allowing a lexical source to grow."""
    if local_subset is not None:
        keys = {str(key) for key in local_subset}
        manifest = dict(manifest, nodes=[
            n for n in manifest.get("nodes", ()) if str(n["local_id"]) in keys])
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def check_native_install(manifest: dict, summary: dict) -> None:
    """The native loader returns partial success for malformed declarations."""
    issues = []
    for kind in ("nodes", "edges", "productions", "rules", "reflexes"):
        items = manifest.get(kind, [])
        if not isinstance(items, list):
            issues.append(f"{kind} must be an array")
            continue
        count = len(items)
        if kind == "productions":
            count = sum(len(item["productions"]) if isinstance(item, dict)
                        and isinstance(item.get("productions"), list) else 1
                        for item in items)
        actual = summary.get(kind, 0)
        if actual != count:
            issues.append(f"{kind} accepted {actual}/{count}")
        for error in summary.get(f"{kind}_skipped", ()):
            issues.append(str(error))
    if len(summary.get("local_node_ids", {})) != summary.get("nodes", 0):
        issues.append("duplicate local node IDs")
    if issues:
        raise ValueError(", ".join(issues))


def agent_installs(s, agent) -> dict:
    """Return the most complete record per ID, scoped to one agent."""
    records = {}
    for node in s.neighbours(agent, "has_seed_install"):
        data = s.node(node)
        attrs = data["attrs"]
        if data["type"] not in ("Seed", "SeedSummary") or not attrs.get("manifest_digest"):
            continue
        sid = attrs.get("seed_id") or attrs.get("id")
        if sid and (sid not in records or data["type"] == "SeedSummary"):
            records[sid] = node
    return records


def available_summaries(s, installed) -> dict:
    """This agent's summaries and unclaimed catalogue entries, in that order.

    A catalogue entry may hold capability edges before native installation.
    Reuse its identity only after a successful load. A receipt owned by a
    different agent is never an available catalogue entry.
    """
    summaries = {}
    for node in s.nodes("SeedSummary"):
        attrs = s.node(node)["attrs"]
        sid = attrs.get("seed_id")
        if installed.get(sid) == node:
            summaries[sid] = node
        elif sid and not attrs.get("manifest_digest"):
            summaries.setdefault(sid, node)
    return summaries


def rule_names(native) -> list[str]:
    """Read installation identity in slot order without serializing rule bodies.

    Tombstones retain their original slots. A disabled rule should not cause
    a provider to reinstall its whole manifest on the next sentence.
    """
    names = getattr(native, "rule_names", None)
    if callable(names):
        return names()
    return [rule.get("name", "") for rule in native.export_rules()]


def active_rule_slots(native, names):
    """Read the live named slots without losing duplicate providers."""
    export_named = getattr(native, "export_rules_named", None)
    if callable(export_named):
        return export_named(list(names))
    return [(slot, rule) for slot, rule in enumerate(native.export_rules())
            if rule.get("active", True) and rule.get("name") in names]


def matching_rule_set(native, manifest) -> bool:
    """Accept a direct install only if every named rule still matches."""
    from substrate.rule_ir import rules_semantically_equal

    declared = manifest["rules"]
    expected = {r["name"]: r for r in declared}
    if not expected or len(expected) != len(declared):
        raise ValueError(f"empty or ambiguous rule set in {manifest['id']}")
    if expected.keys().isdisjoint(rule_names(native)):
        return False
    active = active_rule_slots(native, expected)
    if (len(active) != len(expected)
            or {r["name"] for _, r in active} != expected.keys()
            or not all(rules_semantically_equal(expected[r["name"]], r) for _, r in active)):
        raise ValueError(f"incomplete or conflicting rules for {manifest['id']}")
    return True


def ensure_link_grammar(s, links, *, variables=("src", "tgt")):
    """Declare each unguarded type relation once per source, including on restore."""
    native = getattr(s, "_inner", s)
    existing = {
        (p["src"]["type"], p["edge_type"], p["tgt"]["type"], p.get("provenance"))
        for p in native.grammar_to_json()["productions"]
        if p.get("where") is None and p.get("weight") in (None, {"type": "Lit", "value": 1.0})
    }
    for src, edge, tgt, source in links:
        key = src, edge, tgt, source
        if key in existing:
            continue
        s.add_production({
            "src": {"type": src, "var": variables[0]},
            "edge_type": edge, "tgt": {"type": tgt, "var": variables[1]},
            "where": None, "weight": {"type": "Lit", "value": 1.0},
            "provenance": source,
        })
        existing.add(key)


def rule_slot_owners(s, rules) -> dict:
    """Map dense native slots to their actual provider, even for shared names.

    Rule removal leaves a tombstone in place. Slot order is also preserved
    by checkpoint export and restore.
    """
    owners = {}
    for agent in s.nodes("Agent"):
        for sid, node in agent_installs(s, agent).items():
            attrs = s.node(node)["attrs"]
            start = attrs.get("first_rule")
            count = attrs.get("installed_rules", 0)
            if (type(start) is not int or type(count) is not int
                    or start < 0 or start + count > len(rules)):
                continue
            for slot in range(start, start + count):
                if owners.setdefault(slot, sid) != sid:
                    owners[slot] = ""
    return owners


def record_install(s, agent, node, *, version, digest, result, mode):
    """Bind successful native installation to the persisted graph."""
    inner = getattr(s, "_inner", s)
    inner.set_attr(node, "version", str(version or ""))
    inner.set_attr(node, "manifest_digest", digest)
    inner.set_attr(node, "install_mode", mode)
    if result.get("rules"):
        inner.set_attr(node, "first_rule", result["first_rule"])
        inner.set_attr(node, "installed_rules", result["rules"])
    inner.set_attr(node, "installed_nodes", json.dumps(
        result.get("local_node_ids", {}), separators=(",", ":")))
    if not inner.has_edge(agent, "has_seed_install", node):
        inner.add_edge_unchecked(agent, "has_seed_install", node)


def verify_install(s, node, sid, digest, native, rule_names):
    """Refuse stale data or missing native content instead of overlaying it."""
    attrs = s.node(node)["attrs"]
    if attrs.get("manifest_digest") != digest:
        raise ValueError(f"seed conflict for {sid!r}: installed manifest differs")
    ids = json.loads(attrs["installed_nodes"])
    for declaration in native.get("nodes", ()):
        global_id = ids.get(str(declaration.get("local_id")))
        if global_id is None or not s.has_node(NodeID(global_id)) or (
                s.node(NodeID(global_id))["type"] != declaration.get("type")):
            raise ValueError(f"incomplete installed nodes for {sid!r}")
    start, count = attrs.get("first_rule", 0), attrs.get("installed_rules", 0)
    if count != len(native.get("rules", ())):
        raise ValueError(f"incomplete installed rules for {sid!r}")
    for slot, rule in enumerate(native.get("rules", ()), start):
        if slot < 0 or slot >= len(rule_names) or (
                rule.get("name") and rule["name"] != rule_names[slot]):
            raise ValueError(f"missing installed rule for {sid!r}: {rule['name']}")
    return {"local_node_ids": ids, "first_rule": start, "rules": count}


def incremental_native_manifest(s, native, previous_ids):
    """Add only new content from a reopened selective provider.

    Retained scaffold endpoints already have a local-to-native mapping. Turn
    these into the loader's typed references only if the match is unique.
    """
    incoming = {str(n["local_id"]): n for n in native.get("nodes", ())}
    fresh = {k: n for k, n in incoming.items() if k not in previous_ids}
    edges = []
    for edge in native.get("edges", ()):
        if not any(str(edge[end].get("local")) in fresh for end in ("src", "tgt")):
            continue
        edge = dict(edge)
        for end in ("src", "tgt"):
            local = str(edge[end].get("local"))
            if local not in previous_ids:
                continue
            existing = NodeID(previous_ids[local])
            data = s.node(existing)
            for attr in ("name", "id"):
                value = data["attrs"].get(attr)
                if not isinstance(value, str):
                    continue
                matches = [n for n in s.nodes(data["type"])
                           if s.node(n)["attrs"].get(attr) == value]
                if matches == [existing]:
                    edge[end] = {"type": data["type"], attr: value}
                    break
            else:
                raise ValueError(f"cannot uniquely reopen local endpoint {local}")
        edges.append(edge)
    return dict(native, nodes=list(fresh.values()), edges=edges,
                rules=[], reflexes=[], productions=[])
