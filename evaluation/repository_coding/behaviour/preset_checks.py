"""Additional Ozma checks. Run only inside the guest beside the supplied fixture."""
from dataclasses import replace
import unittest

from test_mesh_manipulation import AdjustmentFixture, compile_example


class Options(AdjustmentFixture, unittest.TestCase):
    def setUp(self):
        self.setup_adjustments()
        self.seen = []
        self.rows = [{"label": "Morning", "value": 20}]
        self.change = None

    def provide(self, actor, pair):
        self.seen.append((actor, pair))
        if self.change:
            self.change()
        return self.rows

    def ready(self, key="lights", field="brightness", **kwargs):
        self.setup_link(key, field, presets=self.provide, **kwargs)
        self.seen.clear()

    def project(self):
        snap = self.mesh.surface("panel")
        if snap is None:
            return None
        compile_example(snap)
        data = snap["definition"]["meta"]["ozma_ir"]["composition"]
        for hint in data.get("adjustments", {}).values():
            self.assertNotIn("presets", hint)
        if "presets" not in data:
            return None
        self.assertEqual(set(data["presets"]), {"41"})
        return data["presets"]["41"]

    def omitted(self):
        self.assertIsNone(self.project())
        self.assertFalse(self.seen)

    def test_no_default(self):
        self.omitted()

    def test_refresh_and_snapshot(self):
        self.ready()
        first = self.project()
        self.rows[0]["label"] = "Noon"
        self.assertEqual(self.project(), self.rows)
        self.assertEqual(first, [{"label": "Morning", "value": 20}])
        self.assertEqual(self.seen, [(self.link.seat, ("lights", "brightness"))] * 2)
        first[0]["value"] = 3
        self.assertEqual(self.rows[0]["value"], 20)

    def test_timer_range(self):
        self.ready("timer", "duration")
        self.rows = [{"label": "Quick", "value": 1}, {"label": "Day", "value": 86400}]
        self.assertEqual(self.project(), self.rows)
        self.assertEqual(self.seen, [(self.link.seat, ("timer", "duration"))])
        for invalid in [0, 86401, False]:
            self.rows[0]["value"] = invalid
            self.assertEqual(self.project(), [])

    def test_limits(self):
        self.ready()
        self.rows = [{"label": "L" * 31 + str(i), "value": v} for i, v in enumerate([0, 1, 2, 3, 4, 5, 6, 100])]
        self.assertEqual(self.project(), self.rows)
        self.rows.append({"label": "Extra", "value": 40})
        self.assertEqual(self.project(), [])

    def test_label_policy(self):
        self.ready()
        for label in [None, 4, "\n", " x", "x ", "", "?", "∆", "a" * 33, "a\nb"]:
            self.rows = [{"label": label, "value": 9}]
            self.assertEqual(self.project(), self.rows if label in ("?", "∆") else [])

    def test_malformed_rows(self):
        self.ready()
        for bad in [None, {"label": "x"}, {"value": 8}, {"label": "x", "value": 8, "link": "extra"}, 2]:
            self.rows = [{"label": "A", "value": 1}, bad]
            self.assertEqual(self.project(), [])

    def test_malformed_container(self):
        self.ready()
        for bad in [None, (), {}, "options", 8, tuple(self.rows)]:
            self.rows = bad
            self.assertEqual(self.project(), [])

    def test_failure_does_not_remove_adjustment(self):
        self.ready()

        def unavailable():
            raise ValueError("unavailable")

        self.change = unavailable
        self.assertEqual(self.project(), [])
        self.change = None
        self.assertEqual(self.project(), self.rows)

    def test_no_shared_or_guest(self):
        for audience in ["shared", "guest"]:
            self.ready(audience=audience)
            self.omitted()

    def test_invisible(self):
        self.ready()
        self.mesh.endpoints["panel"] = replace(self.endpoint, occupied=True)
        self.omitted()

    def test_missing_control(self):
        self.ready()
        self.mesh.endpoints["panel"] = replace(self.endpoint, control=frozenset())
        self.omitted()

    def test_missing_admission(self):
        self.ready()
        self.admitted = False
        self.omitted()

    def test_expiry(self):
        self.ready()
        self.now = 16
        self.omitted()

    def test_different_binding(self):
        self.ready()
        self.assertTrue(self.owner.release(self.link.seat, self.link.binding))
        self.assertTrue(self.owner.acquire(self.link.seat, consent=True))
        self.omitted()

    def test_seek_has_no_static_range(self):
        self.ready("film", "seek", epoch=3)
        self.omitted()

    def test_revoke_in_callback(self):
        self.ready()
        self.change = lambda: setattr(self, "granted", False)
        self.assertIsNone(self.project())
        self.assertEqual(len(self.seen), 1)

    def test_detach_in_callback(self):
        self.ready()
        self.change = self.link.disconnect
        self.assertIsNone(self.project())
        self.assertEqual(len(self.seen), 1)
