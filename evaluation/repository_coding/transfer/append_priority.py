"""Post-review comparisons of public diagnostics on more than one invalid input."""
import unittest

from test_ozmapack_layouts import MemoryPack


def extend(workspace, revision, **changes):
    options = dict(layout="stream", expected=revision, max_edges=0, max_leaf_bytes=1)
    workspace.bounded_append("a", b"!", **(options | changes))


class Priority(unittest.TestCase):
    def setUp(self):
        self.pack = self.enterContext(MemoryPack())
        with self.pack.workspace(expected=self.pack.head) as workspace:
            self.revision = workspace.put("a", b"x")
        self.closed = workspace

    def test_closed_before_bad_limit(self):
        with self.assertRaisesRegex(ValueError, "closed workspace"):
            extend(self.closed, self.revision, max_edges=-1)

    def test_stale_before_bad_limit(self):
        with self.assertRaisesRegex(ValueError, "stale revision"), self.pack.workspace(expected=self.pack.head) as w:
            extend(w, "stale", max_edges=-1)

    def test_layout_before_duplicate(self):
        with self.pack.workspace(expected=self.pack.head) as w:
            extend(w, self.revision)
            with self.assertRaisesRegex(ValueError, "unknown OzmaPack layout"):
                extend(w, self.revision, layout="unknown")

    def test_bad_limit_before_duplicate(self):
        with self.pack.workspace(expected=self.pack.head) as w:
            extend(w, self.revision)
            with self.assertRaisesRegex(ValueError, "invalid append limit"):
                extend(w, self.revision, max_edges=-1)

    def test_remote_message(self):
        self.pack.blocks = lambda key: self.fail("unexpected provider call")
        with self.assertRaisesRegex(ValueError, "^bounded append requires local blocks$"), \
                self.pack.workspace(expected=self.pack.head) as w:
            extend(w, self.revision)
