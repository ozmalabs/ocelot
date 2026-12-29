"""Additional post-comparison policy checks. Execute only in the controller guest."""
from dataclasses import replace
import unittest

from test_mesh_manipulation import AdjustmentFixture, compile_example


class ClientPolicy(AdjustmentFixture, unittest.TestCase):
    PAIR = ("lights", "brightness")

    def setUp(self):
        self.setup_adjustments()
        self.rows = [dict(label="Day", value=12)]
        self.change = lambda: None
        self.reads = []

        def offer(seat, pair):
            self.reads.append((seat, pair))
            self.change()
            return self.rows

        self.setup_link(*self.PAIR, presets=offer)
        self.reads.clear()

    def read(self):
        snap = self.mesh.surface("panel")
        if snap is None:
            return None
        compile_example(snap)
        fields = snap["definition"]["meta"]["ozma_ir"]["composition"]
        return fields.get("presets", {}).get("41")

    def test_label_and_row_maxima(self):
        self.rows = [dict(label="明" * 11 + str(i), value=i) for i in range(6)]
        self.assertEqual(self.read(), self.rows)
        self.rows.append(dict(label="Other", value=95))
        self.assertEqual(self.read(), [])
        self.rows.pop()
        self.rows[2]["label"] += "!"
        self.assertEqual(self.read(), [])

    def test_duplicate_label(self):
        self.rows.append(dict(label="Day", value=30))
        self.assertEqual(self.read(), [])

    def test_duplicate_number(self):
        self.rows.append(dict(label="Dark", value=12))
        self.assertEqual(self.read(), [])

    def test_plain_integer(self):
        self.rows[0]["value"] = True
        self.assertEqual(self.read(), [])

    def test_unreadable_slot(self):
        method = self.owner.operation.presets
        self.assertIsNone(method(self.link.seat, ("x", "unassigned")))
        self.assertFalse(self.reads)

    def test_direct_grant(self):
        self.granted = False
        self.assertEqual(self.owner.operation.presets(self.link.seat, self.PAIR), [])
        self.assertFalse(self.reads)

    def test_require_callable(self):
        with self.assertRaises(ValueError):
            self.setup_link(*self.PAIR, presets=())

    def test_unavailable(self):
        for fault in [OSError, KeyError, ValueError]:
            def reject():
                raise fault("unavailable")
            self.change = reject
            self.assertEqual(self.read(), [])

    def test_programming_error(self):
        def reject():
            raise RuntimeError("bad callback")
        self.change = reject
        with self.assertRaisesRegex(RuntimeError, "bad callback"):
            self.read()

    def test_ownership_term(self):
        self.owner.binding = replace(self.owner.binding, term=self.owner.binding.term + 1)
        self.assertIsNone(self.read())
        self.assertFalse(self.reads)

    def test_changed_destination(self):
        binding = self.owner.binding
        self.owner.binding = replace(binding, seat=replace(binding.seat, endpoint="other"))
        self.assertIsNone(self.read())
        self.assertFalse(self.reads)

    def test_read_only_during_read(self):
        self.change = lambda: setattr(self.mesh, "read_only", frozenset({"lights"}))
        self.assertIsNone(self.read())
        self.assertEqual(self.reads, [(self.link.seat, self.PAIR)])

    def test_claim_replaced_during_read(self):
        def refresh():
            room, token = self.mesh._claims[self.PAIR]
            self.mesh._claims[self.PAIR] = room, replace(token)
        self.change = refresh
        self.assertIsNone(self.read())
        self.assertEqual(self.reads, [(self.link.seat, self.PAIR)])

    def test_endpoint_replaced_during_read(self):
        def refresh():
            self.mesh.endpoints["panel"] = replace(self.endpoint, audience="shared")
        self.change = refresh
        self.assertIsNone(self.read())
        self.assertEqual(self.reads, [(self.link.seat, self.PAIR)])
