#!/usr/bin/env python3
"""Bounded offline probe: component/schema transfer over ordered effects.

Question: can an ordered-effects transformation be acquired from a small set
of seen graph examples and reused on unseen ordered-effects examples using ONLY
the existing Rust Terms `AntiUnifyWitness` and `Substitute`?

Representation (mechanical graph ingest):
  Each example is a graph node `EffectExample` with attrs
    {case_id, family, group, source, target}
  where `source` and `target` are ordered traces of effect components
    [category, operation, target_resource].
  Seen examples share a group `train:<family>`; held-out examples are grouped
  `heldout:<family>` and are not present in the training query.

Acquisition + transfer (the Term tree built below; all reasoning is in Rust):
  1. `srcs = MapList(NodesWhere(EffectExample, group=train:<family>), Attr(source))`
  2. `tgts = MapList(NodesWhere(EffectExample, group=train:<family>), Attr(target))`
  3. `gs = fst(AntiUnifyWitness(srcs))`   -- acquired source template
  4. `gt = fst(AntiUnifyWitness(tgts))`   -- acquired target template
  5. `al = AntiUnifyWitness([gs, unseen_source])`
     -> sigma_unseen = witness of the unseen source against gs
  6. `pred = Substitute(gt, sigma_unseen)` -- path-keyed component transfer

Python is only the fixture builder + mechanical runner/scorer.  It builds Term
JSON, calls the Rust evaluator, and compares returned values with fixture
targets; it does not decide graph state or implement a decision algorithm.

Run (isolated extension):
  PYTHONPATH=/tmp/opencode/ozma-bundle-repro/py python3 scripts/component_transfer_probe.py
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    import substrate_rs as srs
except ImportError:  # local fallback path; normally the caller supplies PYTHONPATH
    sys.path.insert(0, os.path.join(ROOT, "runners", "dsl", "python"))
    import substrate_rs as srs

WILD = "·?·"


# --------------------------------------------------------------------------- #
# Mechanical Term-JSON builders (no decisions -- graph/term construction only)
# --------------------------------------------------------------------------- #
def _lit(value):
    return {"type": "Lit", "value": value}


def _var(name):
    return {"type": "Var", "name": name}


def _attr(node, key):
    return {"type": "Attr", "node": node, "key": key}


def _let(name, value, body):
    return {"type": "Let", "name": name, "value": value, "body": body}


def _index(seq, index):
    return {"type": "IndexAt", "seq": seq, "index": index}


def _anti_unify_witness(values):
    return {"type": "AntiUnifyWitness", "values": values, "wild": WILD}


def _substitute(template, sigma):
    return {"type": "Substitute", "template": template, "sigma": sigma, "wild": WILD}


def _nodes_where(node_type, key, value):
    return {"type": "NodesWhere", "node_type": node_type, "attr_key": key, "value": value}


def _pick_unique(source):
    return {"type": "PickUnique", "source": source}


def _map_list(source, var_name, value):
    return {"type": "MapList", "source": source, "var_name": var_name, "value": value}


def _vec(items):
    return {"type": "Vec", "items": list(items)}


def transfer_term(family: str, case_id: str) -> dict:
    """Acquire source/target templates from train:<family> and transfer to case_id."""
    train_nodes = _nodes_where("EffectExample", "group", _lit(f"train:{family}"))
    holdout_node = _pick_unique(
        _nodes_where("EffectExample", "case_id", _lit(case_id))
    )
    # sigma_unseen is the second witness of AUW([source_template, unseen_source]).
    body = _let(
        "gs",
        _index(_anti_unify_witness(_var("srcs")), _lit(0)),
        _let(
            "gt",
            _index(_anti_unify_witness(_var("tgts")), _lit(0)),
            _let(
                "u",
                _attr(holdout_node, "source"),
                _let(
                    "al",
                    _anti_unify_witness(_vec([_var("gs"), _var("u")])),
                    _substitute(
                        _var("gt"),
                        _index(_index(_var("al"), _lit(1)), _lit(1)),
                    ),
                ),
            ),
        ),
    )
    return _let(
        "srcs",
        _map_list(train_nodes, "n", _attr(_var("n"), "source")),
        _let(
            "tgts",
            _map_list(train_nodes, "n", _attr(_var("n"), "target")),
            body,
        ),
    )


def template_only_term(family: str) -> dict:
    """Negative-control baseline: return acquired target template without transfer."""
    train_nodes = _nodes_where("EffectExample", "group", _lit(f"train:{family}"))
    return _let(
        "tgts",
        _map_list(train_nodes, "n", _attr(_var("n"), "target")),
        _index(_anti_unify_witness(_var("tgts")), _lit(0)),
    )


# --------------------------------------------------------------------------- #
# Fixture: ordered effect traces are [category, operation, target_resource].
# Targets are authored expected outputs for each family's transformation.
# --------------------------------------------------------------------------- #
def _change_category(seq, position, category):
    out = [list(effect) for effect in seq]
    out[position][0] = category
    return out


def _append_audit(seq):
    return [list(effect) for effect in seq] + [["audit", "log", "/audit"]]


def _middle_insert_audit(seq):
    out = [list(effect) for effect in seq]
    return [out[0], ["audit", "log", "/audit"]] + out[1:]


def _swap_first_two(seq):
    out = [list(effect) for effect in seq]
    return [out[1], out[0], out[2]]


def _fixture():
    examples = []

    def add_family(family, train_sources, heldout_sources, transform):
        for i, source in enumerate(train_sources):
            examples.append(
                {
                    "case_id": f"{family}_t{i}",
                    "family": family,
                    "group": f"train:{family}",
                    "source": source,
                    "target": transform(source),
                }
            )
        for i, source in enumerate(heldout_sources):
            examples.append(
                {
                    "case_id": f"{family}_h{i}",
                    "family": family,
                    "group": f"heldout:{family}",
                    "source": source,
                    "target": transform(source),
                }
            )

    relabel_train = [
        [["dom", "click", "#a"], ["network", "fetch", "/a"], ["dom", "render", "#l"]],
        [["dom", "focus", "#b"], ["network", "load", "/b"], ["dom", "paint", "#g"]],
        [["dom", "keypress", "#c"], ["network", "send", "/c"], ["dom", "read", "#f"]],
        [["dom", "input", "#d"], ["network", "patch", "/d"], ["dom", "write", "#cell"]],
    ]
    relabel_heldout = [
        [["dom", "submit", "#e"], ["network", "post", "/v2/e"], ["dom", "focus", "#row"]],
        [["dom", "hover", "#f"], ["network", "stream", "/v2/f"], ["dom", "reset", "#panel"]],
        [["dom", "blur", "#g"], ["network", "delete", "/v2/g"], ["dom", "close", "#dialog"]],
    ]
    add_family(
        "relabel_category",
        relabel_train,
        relabel_heldout,
        lambda seq: _change_category(seq, 1, "network_guarded"),
    )

    varying_train = [
        [["dom", "click", "#a"], ["network", "fetch", "/a"]],
        [["input", "change", "#b"], ["network", "load", "/b"]],
        [["storage", "get", "k1"], ["network", "send", "/c"]],
        [["form", "submit", "#d"], ["network", "patch", "/d"]],
    ]
    varying_heldout = [
        [["clipboard", "copy", "#e"], ["network", "post", "/v2/e"]],
        [["audio", "play", "#f"], ["network", "stream", "/v2/f"]],
        [["sensor", "read", "#g"], ["network", "delete", "/v2/g"]],
    ]
    add_family(
        "varying_category",
        varying_train,
        varying_heldout,
        lambda seq: _change_category(seq, 1, "network_guarded"),
    )
    add_family("append_audit", varying_train, varying_heldout, _append_audit)
    add_family("middle_insert", varying_train, varying_heldout, _middle_insert_audit)
    add_family("reorder_pair", relabel_train, relabel_heldout, _swap_first_two)
    return examples


# --------------------------------------------------------------------------- #
# Mechanical graph construction + scoring
# --------------------------------------------------------------------------- #
def _norm(value):
    if isinstance(value, (list, tuple)):
        return [_norm(v) for v in value]
    return value


def _build_graph(examples, *, scramble_targets=False):
    graph = srs._NativeSubstrate()
    for example in examples:
        target = example["target"]
        if scramble_targets:
            # Negative control: break cross-example alignment by rotating the
            # target trace and reversing each component's field order.
            target = [
                list(reversed(effect))
                for effect in (target[1:] + target[:1])
            ]
        graph.add_node(
            "EffectExample",
            {
                "case_id": example["case_id"],
                "family": example["family"],
                "group": example["group"],
                "source": example["source"],
                "target": target,
            },
        )
    return graph


def _sha256(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main() -> int:
    examples = _fixture()
    hull = [e for e in examples if e["group"].startswith("heldout:")]
    families = sorted({e["family"] for e in hull})

    # Basic protocol integrity checks (mechanical).
    for family in families:
        train = [e for e in examples if e["group"] == f"train:{family}"]
        test = [e for e in hull if e["family"] == family]
        assert len(train) >= 2 and len(test) >= 1, (family, len(train), len(test))
        assert all(_norm(e["source"]) != _norm(e["target"]) for e in test), family

    graph = _build_graph(examples)
    scrambled_graph = _build_graph(examples, scramble_targets=True)

    rows = []
    by_family = {family: {"exact": 0, "total": 0} for family in families}
    identity_exact = 0
    template_exact = 0
    scrambled_exact = 0
    wrong_pairing_exact = 0

    # Precompute predictions so wrong-pairing control is mechanical.
    predictions = {}
    for example in hull:
        family = example["family"]
        case_id = example["case_id"]
        prediction = _norm(graph.evaluate(transfer_term(family, case_id), {}))
        predictions[case_id] = prediction
        exact = prediction == _norm(example["target"])
        by_family[family]["total"] += 1
        by_family[family]["exact"] += int(exact)

        identity = _norm(example["source"])
        if identity == _norm(example["target"]):
            identity_exact += 1
        if _norm(graph.evaluate(template_only_term(family), {})) == _norm(example["target"]):
            template_exact += 1
        scrambled_pred = _norm(scrambled_graph.evaluate(transfer_term(family, case_id), {}))
        if scrambled_pred == _norm(example["target"]):
            scrambled_exact += 1

        rows.append(
            {
                "case_id": case_id,
                "family": family,
                "exact": exact,
                "prediction": prediction,
                "expected": _norm(example["target"]),
            }
        )

    # Wrong-pairing control: pair each held-out prediction with the NEXT held-out
    # example's target in the same family (cyclic); mechanically scored.
    held_by_family = {}
    for example in hull:
        held_by_family.setdefault(example["family"], []).append(example)
    for family, family_cases in held_by_family.items():
        for i, example in enumerate(family_cases):
            other_target = _norm(family_cases[(i + 1) % len(family_cases)]["target"])
            if predictions[example["case_id"]] == other_target:
                wrong_pairing_exact += 1

    total_heldout = len(hull)
    total_exact = sum(v["exact"] for v in by_family.values())
    unsupported_families = [
        f for f in families
        if by_family[f]["exact"] != by_family[f]["total"]
    ]
    native_path = os.path.abspath(getattr(srs, "_native").__file__)
    report = {
        "probe": "component_transfer_probe",
        "method": "Rust AntiUnifyWitness + Substitute over graph-resident ordered effect examples",
        "claim_boundary": (
            "bounded synthetic ordered-effects schema transfer; "
            "not natural task prevalence, not arbitrary transformation acquisition, "
            "no performance/speed claim"
        ),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "substrate_rs_init": os.path.abspath(srs.__file__),
            "native_path": native_path,
            "native_sha256": _sha256(native_path),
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
            "honest_null_families": {
                f: by_family[f]["exact"] == 0 for f in unsupported_families
            },
        },
        "negative_controls": {
            "identity_source_baseline_exact": identity_exact,
            "target_template_only_baseline_exact": template_exact,
            "scrambled_target_acquisition_exact": scrambled_exact,
            "wrong_heldout_target_pairing_exact": wrong_pairing_exact,
            "heldout_total": total_heldout,
        },
        "cases": rows,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
