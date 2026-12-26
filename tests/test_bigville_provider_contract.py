"""An adapter cannot infer provider parameters from a choice the graph did not make."""
import pytest

from worlds import bigville_ocelot_adapter as adapter


def test_legacy_tuple_only_recovers_one_option():
    selected = {"action": "move", "kind": "box"}
    desk = dict(selected, destination="desk")
    shelf = dict(selected, destination="shelf")
    assert adapter._selected_affordance(selected, 0, [desk]) == desk
    assert adapter._selected_affordance(dict(selected, trade=None), 0, [desk]) == desk
    with pytest.raises(ValueError, match="Ambiguous"):
        adapter._selected_affordance(selected, 0, [desk, shelf])
    assert adapter._selected_affordance(selected, 0, [dict(desk, kind="key")]) == selected


def test_missing_duplicate_or_inconsistent_option_ids_cannot_transfer_parameters():
    selected = {"action": "move", "kind": "box"}
    desk = dict(selected, option_id=1, destination="desk")
    shelf = dict(selected, option_id=2, destination="shelf")
    assert adapter._selected_affordance(selected, 2, [shelf, desk]) == shelf
    for options in ([desk], [shelf, shelf], [dict(shelf, kind="key")]):
        with pytest.raises(ValueError, match="one matching option"):
            adapter._selected_affordance(selected, 2, options)


def test_partial_provider_cannot_start_a_resident(monkeypatch):
    monkeypatch.setattr(adapter, "_bigville_seed", lambda name: {
        "id": name, "rules": [{"name": "invalid", "match": "invalid"}]})
    with pytest.raises(ValueError, match="rules accepted 0/1"):
        adapter.BigvilleOcelotResident("Example")
