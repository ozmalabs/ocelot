"""Check predicted reads against the parent writer in the isolated SDK guest."""
from dataclasses import asdict, replace
import unittest
from unittest.mock import patch

from ozma_sdk.ozmapack import CHUNK, GROUP_LEAF, PAGE
from ozma_sdk.ozmapack_dependencies import Pin
from ozma_sdk.ozmapack_sparse_estimate import estimate_sparse_rebuild
from test_ozmapack_layouts import MemoryPack

LAYOUTS = (("stream", CHUNK), ("paged", PAGE), ("grouped", GROUP_LEAF))


def estimate(pack, layout, operation, **bounds):
    pin = Pin(pack.head, "obj", "native", pack.resolve("obj").revision)
    return estimate_sparse_rebuild(pack, pack.id, pin, layout=layout, operation=operation,
                                   max_edges=262144, max_nodes=32768, **bounds)


class OtherLeafChecks(unittest.TestCase):
    def compare(self, operation, sample):
        for layout, unit in LAYOUTS:
            size, args = sample(unit)
            with self.subTest(layout=layout), MemoryPack() as pack:
                with pack.workspace(expected=pack.head) as staged:
                    staged.put("obj", b"a" * size, layout=layout)
                if operation == "truncate":
                    bounds = {"size": args[0]}
                else:
                    span = len(args[1]) if operation == "sparse_write" else args[1]
                    bounds = {"offset": args[0], "length": span}
                plan = estimate(pack, layout, operation, **bounds)
                old = asdict(plan)
                with patch.object(pack, "_block", side_effect=AssertionError("read while predicting")):
                    predicted = plan.writer_leaf_reads, plan.writer_leaf_bytes
                    self.assertEqual((type(predicted[0]), type(predicted[1])), (int, int))
                    self.assertEqual(asdict(plan), old)
                revision = pack.resolve("obj").revision
                with pack.workspace(expected=pack.head) as staged, patch.object(pack, "_block", wraps=pack._block) as reads:
                    writer = getattr(staged, layout + "_" + operation)
                    writer("obj", *args, expected=revision, max_nodes=plan.source.nodes,
                           max_edges=plan.source.edges, max_rebuild_edges=plan.rebuild_edges)
                sizes = [call.args[1] for call in reads.call_args_list if call.args[2] == 0]
                self.assertEqual(predicted, (len(sizes), sum(sizes)))

    def test_partially_punch_both_ends_across_a_whole_leaf(self):
        self.compare("punch", lambda unit: (2*unit + 13, (unit - 1, unit + 10)))

    def test_punch_past_a_short_final_leaf(self):
        self.compare("punch", lambda unit: (2*unit + 13, (unit, 10*unit)))

    def test_overlapping_write_and_extension_do_not_duplicate_the_tail(self):
        self.compare("sparse_write", lambda unit: (unit + 9, (unit - 1, b"x" * (unit + 30))))

    def test_write_beyond_aligned_end(self):
        self.compare("sparse_write", lambda unit: (2*unit, (3*unit + 3, b"!")))

    def test_truncate_at_leaf_boundary(self):
        self.compare("truncate", lambda unit: (5*unit + 7, (unit,)))

    def test_recalculate_on_a_detached_replacement(self):
        with MemoryPack() as pack:
            with pack.workspace(expected=pack.head) as staged:
                staged.put("obj", b"a" * (CHUNK + 23), layout="stream")
            plan = estimate(pack, "stream", "truncate", size=CHUNK - 1)
        for size, expected in [(CHUNK, (0, 0)), (CHUNK - 1, (1, CHUNK)), (CHUNK + 32, (1, 23))]:
            revised = replace(plan, result_size=size)
            self.assertEqual((revised.writer_leaf_reads, revised.writer_leaf_bytes), expected)
