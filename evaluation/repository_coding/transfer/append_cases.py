"""Extra SDK checks loaded as a separate test module in the disposable guest."""
import inspect
import json
import unittest
from unittest.mock import patch

from ozma_sdk.ozmapack import CHUNK, Workspace
from ozma_sdk.ozmapack_append_estimate import estimate_append
from ozma_sdk.ozmapack_dependencies import Pin
from test_ozmapack_layouts import MemoryPack


class Additional(unittest.TestCase):
    def test_keep_ordinary_signature(self):
        params = inspect.signature(Workspace.append).parameters
        self.assertEqual(list(params), ["self", "key", "data", "layout", "expected", "rep"])
        self.assertEqual(params["rep"].default, "native")
        self.assertTrue(all(params[name].kind is inspect.Parameter.KEYWORD_ONLY
                            for name in ("layout", "expected", "rep")))

    def test_both_limits_required_as_keywords(self):
        params = inspect.signature(Workspace.bounded_append).parameters
        for name in ("max_edges", "max_leaf_bytes"):
            self.assertIs(params[name].kind, inspect.Parameter.KEYWORD_ONLY)
            self.assertIs(params[name].default, inspect.Parameter.empty)

    def test_check_before_decoding_an_oversized_branch(self):
        decode = json.loads

        def forbid_branch(raw, *args, **kwargs):
            if isinstance(raw, (bytes, bytearray)) and raw.startswith(b'["branch",['):
                self.fail("decoded a branch larger than the allowance")
            return decode(raw, *args, **kwargs)

        with MemoryPack() as p:
            with p.workspace(expected=p.head) as w:
                rev = w.put("a", bytes(CHUNK + 3))
            with p.workspace(expected=p.head) as w:
                with patch.object(json, "loads", forbid_branch), patch.object(
                        w, "_store", side_effect=AssertionError("premature store")):
                    with self.assertRaisesRegex(ValueError, "edge limit"):
                        w.bounded_append("a", b"!", layout="stream", expected=rev, max_edges=1, max_leaf_bytes=3)
                w.bounded_append("a", b"!", layout="stream", expected=rev, max_edges=2, max_leaf_bytes=3)
            self.assertEqual(p.resolve("a").read(CHUNK, 4), bytes(3) + b"!")

    def test_invalid_limits_do_not_consume_the_binding(self):
        with MemoryPack() as p:
            with p.workspace(expected=p.head) as w:
                rev = w.put("a", b"x")
            with p.workspace(expected=p.head) as w:
                for name in ("max_edges", "max_leaf_bytes"):
                    for bad in (True, False, 1.0, -1, "1", None):
                        opts = dict(max_edges=0, max_leaf_bytes=1)
                        opts[name] = bad
                        with self.assertRaisesRegex(ValueError, "invalid append limit"):
                            w.bounded_append("a", b"y", layout="stream", expected=rev, **opts)
                w.bounded_append("a", b"y", layout="stream", expected=rev, max_edges=0, max_leaf_bytes=1)
            self.assertEqual(p.resolve("a").read(0, 2), b"xy")

    def test_independent_allowances_inside_one_batch(self):
        with MemoryPack() as p:
            with p.workspace(expected=p.head) as w:
                revs = {key: w.put(key, key.encode()) for key in ("a", "b", "c")}
            with p.workspace(expected=p.head) as w:
                for key, rev in revs.items():
                    w.bounded_append(key, b"2", expected=rev, layout="stream", max_edges=0, max_leaf_bytes=1)
            for key in revs:
                self.assertEqual(p.resolve(key).read(0, 2), key.encode() + b"2")

    def check_boundaries(self, layout):
        for size in (0, 1, 4096, 16385, CHUNK - 1, CHUNK, CHUNK + 1, 2 * CHUNK + 7):
            with self.subTest(layout=layout, size=size), MemoryPack() as p:
                with p.workspace(expected=p.head) as w:
                    rev = w.put("a", bytes(size), layout=layout)
                pin = Pin(p.head, "a", "native", rev)
                plan = estimate_append(p, p.id, pin, layout=layout, length=2, max_edges=65536)
                limits = dict(max_edges=plan.writer_edges, max_leaf_bytes=plan.writer_leaf_bytes)
                with p.workspace(expected=p.head) as w:
                    for name, value in limits.items():
                        if value:
                            with patch.object(w, "_store", side_effect=AssertionError("premature store")):
                                with self.assertRaises(ValueError):
                                    w.bounded_append("a", b"xy", layout=layout, expected=rev,
                                                     **(limits | {name: value - 1}))
                    w.bounded_append("a", b"xy", layout=layout, expected=rev, **limits)
                self.assertEqual(p.resolve("a").read(size, 2), b"xy")
                p.verify(expected=p.head)

    def test_stream_boundaries(self):
        self.check_boundaries("stream")

    def test_grouped_boundaries(self):
        self.check_boundaries("grouped")

    def test_paged_boundaries(self):
        self.check_boundaries("paged")
