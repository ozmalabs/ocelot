"""Exercise the graph experiment composer and compare executable rules.

The direct probe loads the graph-resident meta-rule and explicitly runs
the graph-first cycle. The second check uses ground_concern and compares
all authored rules against the fallback through the native canonical IR.
The matrix covers judge, adoption, seed variation, threshold shifts,
embedding and structural edits. Replay and other variation builders can
still route through Python.

Run: PYTHONPATH=runners/dsl/python:.:scripts python3 \\
    scripts/jabberwock_experiment_composer_in_graph.py
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "runners", "dsl", "python"), os.path.join(ROOT, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from substrate.boot_core import boot_core
from substrate.seed_loader import manifest_for
from substrate.rule_ir import rules_semantically_equal
import domains.reflective_faculty as rf


class _Agent:
    """Minimal duck-typed agent wrapper -- identical shape to the
    tests/test_experiment_composer*.py fixtures (harness glue only)."""
    def __init__(self, s, agent_node):
        self.s = s
        self.inner = s._inner
        self.agent = agent_node


def _fresh_agent_with_lexicon() -> _Agent:
    s, agent_node = boot_core()
    ag = _Agent(s, agent_node)
    ag.s._inner.load_seed_manifest(manifest_for("relation_vocabulary"), ag.agent)
    return ag


def _agent_with_grid_navigation() -> _Agent:
    ag = _fresh_agent_with_lexicon()
    ag.s._inner.load_seed_manifest(manifest_for("grid_navigation"), ag.agent)
    return ag


def _axis(ag, tag, preds):
    return ag.s.add_node("CapabilityAxis", {
        "is_axis": 1.0, "capability_keys": [tag], "induced": 1.0,
        "residual_predicates": preds, "from_observation": 1.0, "source": "concern_induction",
    })


# ---------------------------------------------------------------------------
# SECTION 1 -- direct seed-level probes of the parametric mint rule
# (mechanical: install the seed, mint a ComposeRequest with explicit flags,
# tick, read back export_rules()) across the FULL equivalence matrix: the
# previously-exact-5 shapes PLUS the residual partial combos this commit
# closes.
# ---------------------------------------------------------------------------
MATRIX = [
    # (label, preds, needs_grid)
    ("mint alone (test only)", ["test"], False),
    ("full autonomy-gate combo (test+send+judge+gradient+adopt)",
     ["test", "send", "judge", "gradient", "adopt"], True),
    ("bare vary (test+vary+send+judge)", ["test", "vary", "send", "judge"], True),
    ("embed (test+vary+send+judge+embed)", ["test", "vary", "send", "judge", "embed"], True),
    ("structure/flip (test+send+judge+structure+gradient)",
     ["test", "send", "judge", "structure", "gradient", "flip"], True),
    ("structure/swap (same combo, AttrKeyRanking site)",
     ["test", "send", "judge", "structure", "gradient", "swap"], True),
    ("structure/drop (same combo, drop_match_edge)",
     ["test", "send", "judge", "structure", "gradient", "drop"], True),
    ("structure/guard (same combo, add_match_guard)",
     ["test", "send", "judge", "structure", "gradient", "guard"], True),
    ("--- residual THIS COMMIT closes (never minted by any exact combo before) ---", None, None),
    ("test+send (no judge/vary/gradient/structure/embed at all)", ["test", "send"], False),
    ("test+send+judge+gradient, NO adopt", ["test", "send", "judge", "gradient"], True),
    ("test+send+judge, no variant at all", ["test", "send", "judge"], False),
    ("test+judge, no send", ["test", "judge"], False),
    ("test+judge+structure+flip, no send/adopt/explicit-gradient",
     ["test", "judge", "structure", "flip"], True),
    ("test+vary+judge, no send", ["test", "vary", "judge"], False),
    ("test+vary+judge+structure+flip (vary AND structure together)",
     ["test", "vary", "judge", "structure", "flip"], True),
    ("test+vary+embed+judge+gradient (embed AND gradient together)",
     ["test", "vary", "embed", "judge", "gradient"], True),
]

# ---------------------------------------------------------------------------
# SECTION 2 -- the no-'test' family: judge/adopt fire independently
# (router-generalized in an earlier commit), decorated with inert vary/send/
# gradient/structure/embed or not -- ALL graph-served, router-level.
# ---------------------------------------------------------------------------
NO_TEST_MIGRATED_COMBOS = [
    ("judge alone", {"judge"}, {"judge_experiment_outcome_x"}),
    ("adopt alone", {"adopt"}, {"mark_adopt_ready_x"}),
    ("vary+send+judge (no test)", {"vary", "send", "judge"}, {"judge_experiment_outcome_x"}),
    ("judge+adopt", {"judge", "adopt"}, {"judge_experiment_outcome_x", "mark_adopt_ready_x"}),
    ("vary+judge+adopt", {"vary", "judge", "adopt"}, {"judge_experiment_outcome_x", "mark_adopt_ready_x"}),
]

# ---------------------------------------------------------------------------
# SECTION 3 -- GENUINE WALLS: no-'test' combos with NEITHER judge NOR adopt
# grounded author nothing in EITHER path.
# ---------------------------------------------------------------------------
NO_AUTHORING_WALLS = [
    ("bare vary, no 'test', no judge/adopt", {"vary"}),
    ("bare send, no 'test', no judge/adopt", {"send"}),
    ("vary+send, no 'test', no judge/adopt", {"vary", "send"}),
]


def _probe_matrix_entry(preds, needs_grid):
    """Fire the parametric mint rule directly (bypassing the router) with
    explicit flags derived from `preds`, mechanical mirror of what
    `_route_experiment_composer` itself computes."""
    ag = _agent_with_grid_navigation() if needs_grid else _fresh_agent_with_lexicon()
    ag.s._inner.load_seed_manifest(manifest_for("composer_experiment_graph"), ag.agent)
    if needs_grid:
        rf._ensure_acting_rule_provenance(ag.s, ag.inner)
        rf._ensure_edit_ops(ag.s)
    tag = "demo"
    variation_op = rf._pick_variation_op(ag, preds, tag)
    flags = {
        "requested_capability_keys": [tag],
        "variation_op": variation_op or "",
        "concern_key": tag,
        "has_send": 1.0 if "send" in preds else 0.0,
        "has_vary": 1.0 if "vary" in preds else 0.0,
        "has_judge": 1.0 if "judge" in preds else 0.0,
        "has_gradient": 1.0 if variation_op == "threshold_shift" else 0.0,
        "has_structure": 1.0 if variation_op == "structural_edit" else 0.0,
        "has_embed": 1.0 if "embed" in preds else 0.0,
        "residual_predicates": list(preds),
        "tag": tag, "composed": 0.0,
    }
    cr = ag.s.add_node("ComposeRequest", flags)
    ag.inner.add_edge_unchecked(ag.agent, "wants_experiment_mint_parametric", cr)
    for _ in range(15):
        p = ag.s.tick_graph_then_struct()
        if isinstance(p, (int, float)) and p == 0:
            break
    live = {r.get("name") for r in ag.inner.export_rules() if isinstance(r, dict)}
    return "author_experiment_from_residual_" + tag in live, live


def _equivalence_check(preds, needs_grid):
    """Compare compiled clauses, including rules embedded in the SeedDelta."""
    tag = "eqv_" + "_".join(preds)
    rels = [(p, "X", "Y", "Z") for p in preds]

    oracle_agent = _agent_with_grid_navigation() if needs_grid else _fresh_agent_with_lexicon()
    if needs_grid:
        rf._ensure_acting_rule_provenance(oracle_agent.s, oracle_agent.inner)
        rf._ensure_edit_ops(oracle_agent.s)
    _axis(oracle_agent, tag, list(preds))
    oracle = rf._compose_experiment_rule(oracle_agent, [tag], rels)
    if not oracle.get("grounded"):
        return False, "oracle did not ground"
    oracle_by_name = {r["name"]: r for r in oracle["rules"]}

    ag = _agent_with_grid_navigation() if needs_grid else _fresh_agent_with_lexicon()
    _axis(ag, tag, list(preds))
    g = rf.ground_concern(ag, [tag])
    if g.get("served_by") != "graph":
        return False, f"served_by={g.get('served_by')!r}"
    graph_by_name = {r["name"]: r for r in g["rules"]}
    if set(graph_by_name) != set(oracle_by_name):
        return False, f"rule-name-set mismatch: {set(graph_by_name)} vs {set(oracle_by_name)}"

    for name, oracle_rule in oracle_by_name.items():
        if not rules_semantically_equal(graph_by_name[name], oracle_rule):
            return False, f"{name} has a different compiled rule body"
    return True, "equivalent compiled rules"


def main() -> int:
    print("=" * 100)
    print("Experiment composer checks")
    print("=" * 100)
    header = f"{'branch':<62}{'graph-resident?':<17}{'compiled rules match'}"
    print(header)
    print("-" * len(header))

    all_ok = True
    for label, preds, needs_grid in MATRIX:
        if preds is None:
            print(f"  {label}")
            continue
        ok_probe, _live = _probe_matrix_entry(preds, needs_grid)
        ok_eq, detail = _equivalence_check(preds, needs_grid)
        ok = ok_probe and ok_eq
        all_ok = all_ok and ok
        print(f"{label:<62}{'yes' if ok_probe else 'NO':<17}{'yes' if ok_eq else 'NO — ' + detail}")

    print()
    print("no-'test' family (judge/adopt fire independently, vary/send/gradient/structure/embed inert):")
    for label, rp, expected_names in NO_TEST_MIGRATED_COMBOS:
        res = rf._try_graph_composer(_fresh_agent_with_lexicon(), "experiment", ["x"],
                                      [(h, "Y") for h in rp], rp)
        ok = res is not None and res.get("served_by") == "graph" \
            and {r["name"] for r in res.get("rules", [])} == expected_names
        all_ok = all_ok and ok
        print(f"  {label:<60}{'yes' if ok else 'NO':<17}{'yes (pytest)' if ok else 'NO'}")

    print()
    print("genuine no-authoring WALLS (both paths author nothing):")
    for label, rp in NO_AUTHORING_WALLS:
        res = rf._try_graph_composer(_fresh_agent_with_lexicon(), "experiment", ["demo"],
                                      [(h, "Y") for h in rp], rp)
        declined = res is None
        all_ok = all_ok and declined
        print(f"  {label:<60}{'n/a':<17}{'yes (declined honestly)' if declined else 'NO — fabricated!'}")

    print()
    print("=" * 100)
    print("LIVE ground_concern ROUTING LEDGER (induce_concern -> ground_concern, real production seam)")
    print("=" * 100)
    ledger_probes = [
        ("judge alone", ["judge"]),
        ("adopt alone", ["adopt"]),
        ("test alone", ["test"]),
        ("full (test+send+judge+gradient+adopt, the standing concern's own combo)",
         ["test", "send", "judge", "gradient", "adopt"]),
        ("bare vary (test+vary+send+judge)", ["test", "vary", "send", "judge"]),
        ("embed (test+vary+send+judge+embed)", ["test", "vary", "send", "judge", "embed"]),
        ("structure+flip", ["test", "send", "judge", "structure", "gradient", "flip"]),
        ("gradient, no adopt (THE RESIDUAL THIS COMMIT CLOSES)", ["test", "send", "judge", "gradient"]),
        ("bare test+judge, no send (ALSO closed)", ["test", "judge"]),
        ("vary+send+judge, no 'test'", ["vary", "send", "judge"]),
        ("judge+adopt, no 'test'", ["judge", "adopt"]),
        ("wall: bare vary, no judge/adopt (both paths author nothing)", ["vary"]),
    ]
    for i, (label, preds) in enumerate(ledger_probes):
        ag = _agent_with_grid_navigation() if ("gradient" in preds or "structure" in preds) \
            else _fresh_agent_with_lexicon()
        if "gradient" in preds or "structure" in preds:
            rf._ensure_acting_rule_provenance(ag.s, ag.inner)
            rf._ensure_edit_ops(ag.s)
        _axis(ag, f"driver_ledger_{i}", preds)
        g = rf.ground_concern(ag, [f"driver_ledger_{i}"])
        print(f"  {label:<70} path={g.get('path'):<28} served_by={str(g.get('served_by')):<8} "
              f"grounded={g.get('grounded')}")

    print()
    print("=" * 100)
    print("PASS" if all_ok else "FAIL", "for the experiment branches listed above.")
    print("Replay and other intervention families have separate fallback builders.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
