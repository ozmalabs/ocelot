"""The rule IR compares executable meaning, not authoring-format accidents."""
from __future__ import annotations

from copy import deepcopy

from substrate.rule_ir import canonical_rule_body, rules_semantically_equal


def _rule() -> dict:
    return {
        "name": "canonical_probe",
        "match": [["a", "sees", "b"], ["a", "knows", "c"]],
        "where": {
            "type": "Gt",
            "a": {"type": "Attr", "node": {"type": "Var", "name": "b"}, "key": "score"},
            "b": {"type": "Lit", "value": 0.0},
        },
        "effects": [
            ["add_node", "d", "SeedDelta", {
                "add_rules": '[{"name":"child","match":[],"where":{"type":"Lit","value":true},"effects":[]}]',
                "remove_rules": '["old"]',
            }],
            ["add_edge", "b", "changed_by", "d"],
        ],
    }


def test_rule_ir_normalises_runtime_equivalent_encodings():
    left = _rule()
    right = deepcopy(left)
    right["match"].reverse()
    right["where"]["b"]["value"] = 0
    right["effects"][0][3]["add_rules"] = (
        '[{"effects":[],"where":{"value":true,"type":"Lit"},'
        '"match":[],"name":"child","content_hash":42,"revision":3,'
        '"rule_uid":9,"active":true}]')
    right["effects"][1].append({})

    assert rules_semantically_equal(left, right)
    assert canonical_rule_body(left) == canonical_rule_body(right)


def test_rule_ir_does_not_normalise_away_a_real_guard():
    guarded = _rule()
    unguarded = deepcopy(guarded)
    unguarded["where"] = {"type": "Lit", "value": True}

    assert not rules_semantically_equal(guarded, unguarded)


def test_invalid_rule_has_no_canonical_body():
    assert canonical_rule_body({"name": "broken"}) == ""


def test_rule_ir_preserves_numeric_effect_type_and_integer_precision():
    def write(value):
        return {"name": "store_coordinate", "match": [["a", "sees", "b"]],
                "effects": [["set_attr", "b", "coord", value]]}

    for before, after in [(1, 1.0), (2**53, 2**53 + 1)]:
        left, right = write(before), write(after)
        assert canonical_rule_body(left) and canonical_rule_body(right)
        assert not rules_semantically_equal(left, right)


def test_canonical_effect_types_match_native_readback():
    from substrate_rs import Substrate

    for value in (1, 1.0, 2**53, 2**53 + 1):
        graph = Substrate()._inner
        a, b = graph.add_node("Source", {}), graph.add_node("Target", {})
        graph.add_edge_unchecked(a, "sees", b)
        graph.add_rule({"name": "store_coordinate", "match": [["a", "sees", "b"]],
                        "effects": [["set_attr", "b", "coord", value]]})
        graph.run_rules(max_steps=2)
        stored = graph.node(b)["attrs"]["coord"]
        assert type(stored) is type(value)
        assert stored == value
