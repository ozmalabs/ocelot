"""Boot the agent's core cognition from seeds onto a bare Rust substrate.

This is a world-adapter-layer helper, NOT agent logic. It makes no decisions:
it creates a substrate, adds the agent root, and loads the migrated seeds
(decision_core + learning_core + perception_core) through the Rust seed loader.
The agent's reasoning IS the loaded graph data — the construction Rule, the
decision Terms, the causal predicates, the induction pipeline, the perception
recognitions — all parity-verified (see docs/migration_ledger.md). This module
only assembles them; `tick()` / `run_rules()` runs them.

No `CuriousAgent` Python class is involved: the agent is the graph, running in
Rust. That is the whole point of the migration.
"""
from __future__ import annotations

import json

import substrate_rs as srs
from substrate.seed_loader import normalize_declarative, raw_manifest_for
from substrate.seed_installation import (
    agent_installs, available_summaries, check_native_install, fingerprint,
    record_install, verify_install,
)

# The migrated genuine-cognition seeds — the curiosity agent's decision core.
CORE_SEEDS = ("decision_core", "learning_core", "perception_core",
              "epistemics_core", "motor_core", "experimentation_core",
              "goal_construction", "self_monitoring", "memory_core",
              "reflex_core", "theorem_core", "affective_state_core",
              "episodic_working_memory_core",
              "adaptive_control_core", "generative_world_model",
              "default_mode_core")
# `dual_process_core` (System-1/System-2 arbitration) is AVAILABLE, not
# required: it is a registered seed that any agent or experiment may load
# (load_seeds_into(s, ag, ["dual_process_core"]) or a seed that depends on
# it), but it is not part of the minimal core. When loaded, its enabled
# DualProcessPolicy switches tick()'s Default plan to DualProcess; unlabelled
# legacy rules still settle there (cognitive_cycle::run_unlabelled_legacy).
OPTIONAL_CORE_SEEDS = ("dual_process_core",)


def _add_edge(inner, src, edge_type, tgt):
    """Insert an edge, tolerating both add_edge_unchecked arities."""
    try:
        inner.add_edge_unchecked(src, edge_type, tgt)
    except TypeError:
        inner.add_edge_unchecked(src, edge_type, tgt, {})


def boot_core(seeds=CORE_SEEDS):
    """Create a bare substrate, add the agent root, load the core seeds.

    Returns (substrate, agent_root). The agent root carries the named decision
    Terms (goal_weight_term / action_score_term / quality_term / the causal
    predicates / induction pipeline / perception recognitions) as graph data,
    and the seeded Rules are registered. Mechanical assembly only.
    """
    s = srs.Substrate()
    inner = s._inner
    agent = s.add_node("Agent", {})
    # agent --is_a--> Agent, so Rules matching [agent, is_a, Agent] can fire.
    cls = s.add_node("Agent", {"is_class": True})
    _add_edge(inner, agent, "is_a", cls)
    _install(s, agent, seeds)
    return s, agent


def register_seed_concepts(agent, seed_id: str) -> list:
    """Register a seed's `concepts` (name + definition Term-JSON) into the
    substrate's concept registry so the Rust `Holds` arm resolves them.

    This is the NATIVE concept-seed loader: the old `arc3_seed`/`astronomy_seed`
    installers grounded a seed's concepts via `CuriousAgent.learn_word`; the
    native equivalent is `WorldAdapter.register_concept` → `inner.define_concept`.
    Mechanical seed loading only — the concept's Term decides; this installs it.
    Atoms are listed before the composites that `Holds`-reference them, though
    resolution is at eval time so order is not load-bearing. Returns the names.
    """
    seed = raw_manifest_for(seed_id)
    names = []
    for c in seed.get("concepts", []):
        if not isinstance(c.get("definition"), dict):
            continue
        agent.register_concept(c["name"], c["definition"])
        names.append(c["name"])
    return names


def installed_seeds(s) -> dict:
    """Inventory complete native and profile installs, excluding catalogue data."""
    out = {}
    for kind, field in (("Seed", "id"), ("SeedSummary", "seed_id")):
        for node in s.nodes(kind):
            attrs = s.node(node)["attrs"]
            if attrs.get("install_mode") in ("native", "full") and attrs.get(field):
                out[attrs[field]] = node
    return out


def _manifest(sid):
    if not isinstance(sid, str) or not sid or "/" in sid or "\\" in sid:
        raise ValueError(f"invalid seed id {sid!r}")
    try:
        data = raw_manifest_for(sid)
    except FileNotFoundError:
        # A registry-only bundle names a closure and has no executable body.
        from substrate.seeds import REGISTRY
        import domains.seed_registry  # noqa: F401
        if sid not in REGISTRY.known() or REGISTRY.get(sid).installer is not None:
            raise
        bundle = REGISTRY.get(sid)
        data = {"id": sid, "version": bundle.version, "depends_on": list(bundle.depends_on)}
    if not isinstance(data, dict):
        raise ValueError(f"invalid seed manifest for {sid!r}")
    return data


def _install(s, agent, requested, *, include_dependencies=True):
    """Resolve the manifest closure before mutation, sharing installs by agent."""
    inner = getattr(s, "_inner", s)
    order, seen, visiting = [], set(), set()

    def visit(name):
        if name == "core" or name in seen:
            return
        data = _manifest(name)
        sid = data.get("id") or name
        if sid in visiting:
            raise ValueError(f"cyclic seed dependency involving {sid!r}")
        if sid in seen:
            return
        visiting.add(sid)
        if include_dependencies:
            for dep in data.get("depends_on", ()):
                visit(dep)
        visiting.remove(sid)
        seen.add(sid)
        order.append((sid, data))

    for name in requested:
        visit(name)

    present = agent_installs(s, agent)
    rules = None
    pending = []
    for sid, data in order:
        digest = fingerprint(data)
        native = normalize_declarative(data)
        if sid in present:
            node = present[sid]
            mode = s.node(node)["attrs"]["install_mode"]
            if mode == "slice":
                raise ValueError(f"partial content for {sid!r} requires profile loading")
            if rules is None:
                rules = inner.rule_names()
            # Encyclopedic loads materialize concepts outside the native loader.
            if mode == "full":
                native = dict(native, nodes=data.get("nodes", []))
            verify_install(s, node, sid, digest, native, rules)
            continue
        pending.append((sid, data, native, digest))

    # Check every existing provider before mutating the graph. Defer the
    # receipts to preserve allocation order, even on the first cold boot.
    # If a later manifest fails, successfully installed dependencies still
    # need receipts so the next attempt can reuse them.
    summaries = available_summaries(s, present) if pending else {}
    loaded = []
    try:
        for sid, data, native, digest in pending:
            result = inner.load_seed_manifest(native, agent)
            check_native_install(native, result)
            result["first_rule"] = inner.rule_count() - result["rules"]
            loaded.append((sid, data, result, digest))
    finally:
        for sid, data, result, digest in loaded:
            node = summaries.get(sid)
            if node is None:
                node = s.add_node("Seed", {"id": sid})
            else:
                inner.set_attr(node, "id", sid)
            record_install(s, agent, node, version=data.get("version"),
                           digest=digest, result=result, mode="native")
            present[sid] = node
            for dep in data.get("depends_on", ()):
                if dep in present:
                    _add_edge(inner, node, "depends_on", present[dep])
    # A profile can be extended by an opt-in controller after the initial
    # mirror was built. Keep that existing mirror complete. Bare substrates
    # and data-only additions do not need to export the rule store.
    if any(result.get("rules") or any(
            n.get("type") in ("Program", "Rule") for n in data.get("nodes", ()))
            for _, data, result, _ in loaded):
        if s.nodes("RuleSummary") or s.nodes("ProgramSummary"):
            from domains.self_model import ensure_self_model
            ensure_self_model(s)
    return present


def load_seeds_into(s, agent, seed_ids):
    """Extend a running graph through the same resolver as a cold boot."""
    return _install(s, agent, seed_ids)


def native_seed_record(s, agent, sid):
    """Find the local record for a complete provider or a legacy reader."""
    inner = getattr(s, "_inner", s)
    for kind, key in (("SeedSummary", "seed_id"), ("Seed", "id")):
        if hasattr(inner, "nodes_where"):
            if not inner.has_attr_index(kind, key):
                inner.declare_attr_index(kind, key)
            nodes = inner.nodes_where(kind, key, sid)
        else:
            nodes = s.nodes(kind)
        for node in nodes:
            attrs = s.node(node)["attrs"]
            if attrs.get(key) != sid:
                continue
            if attrs.get("manifest_digest"):
                if (agent is not None and attrs.get("install_mode") in ("native", "full")
                        and inner.has_edge(agent, "has_seed_install", node)):
                    return node
            elif kind == "Seed":
                # Older standalone readers kept only a Seed marker. Never
                # promote a catalogue entry into an installation receipt.
                if agent is None or [n for n in s.nodes("Agent")
                                     if not s.node(n)["attrs"].get("is_class")] == [agent]:
                    return node
    return None


def ensure_native_seeds(s, agent, seed_ids, *, include_dependencies=True):
    """Report newly requested manifests and their native node counts.

    Agent-backed installs share the boot resolver. A bounded profile
    can provide an explicit sequence without also loading every reference
    of each manifest. Standalone readers may use an unowned substrate.
    """
    missing = [sid for sid in dict.fromkeys(seed_ids)
               if native_seed_record(s, agent, sid) is None]
    if not missing:
        return {}
    inner = getattr(s, "_inner", s)
    if agent is not None and hasattr(inner, "load_seed_manifest"):
        receipts = _install(s, agent, missing, include_dependencies=include_dependencies)
        return {sid: len(json.loads(s.node(receipts[sid])["attrs"]["installed_nodes"]))
                for sid in missing}
    loaded = {}
    for sid in missing:
        data = normalize_declarative(_manifest(sid))
        if hasattr(inner, "load_seed_manifest"):
            check_native_install(data, inner.load_seed_manifest(data, None))
        else:
            if any(data.get(k) for k in ("edges", "rules", "reflexes", "productions")):
                raise ValueError(f"native loader required for {sid}")
            for node in data.get("nodes", ()):
                s.add_node(node["type"], dict(node.get("attrs", {})))
        s.add_node("Seed", {"id": sid, "version": data.get("version", "1.0.0")})
        loaded[sid] = len(data.get("nodes", ()))
    return loaded


def ensure_rule_providers(s, agent, seed_ids):
    """Share a bounded set of on-demand rules with later profile loads.

    Older standalone graphs may have installed rules directly. Check every
    such provider before adding anything. Never reactivate a recorded rule
    just because it was later disabled. Callers supply the exact set, as for
    a solver that does not need the rest of its training curriculum.
    """
    from substrate.seed_installation import matching_rule_set
    from substrate.seed_loader import manifest_for

    inner = getattr(s, "_inner", s)
    missing = []
    for sid in dict.fromkeys(seed_ids):
        receipt = native_seed_record(s, agent, sid)
        if receipt is not None and s.node(receipt)["attrs"].get("manifest_digest"):
            continue
        if matching_rule_set(inner, manifest_for(sid)):
            continue
        if receipt is not None:
            raise ValueError(f"legacy marker without rules for {sid!r}")
        missing.append(sid)
    return ensure_native_seeds(s, agent, missing, include_dependencies=False)


def ensure_seed_materialization(s, agent, sid, marker, materialize):
    """Run a reader's extra graph writes once, including after profile boot.

    A previous standalone reader wrote its bare Seed marker after completing
    those writes. The native loader only covers standard manifest fields.
    On a modern receipt mark the additional work after it succeeds, so a
    checkpoint or in-place upgrade retains that state.
    """
    node = native_seed_record(s, agent, sid)
    if node is None:
        ensure_native_seeds(s, agent, (sid,))
        node = native_seed_record(s, agent, sid)
    else:
        attrs = s.node(node)["attrs"]
        if not attrs.get("manifest_digest") or attrs.get(marker):
            return
    materialize()
    s.set_attr(node, marker, True)
