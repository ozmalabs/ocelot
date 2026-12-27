"""Offline SDK diagnostics. Run only in the disposable Python guest."""
import gc
import hashlib
import json
import resource
import sys
import tracemalloc
from statistics import median
from types import SimpleNamespace


def run():
    for key, amount in [(resource.RLIMIT_CPU, 4), (resource.RLIMIT_AS, 512 << 20),
                        (resource.RLIMIT_FSIZE, 8 << 20), (resource.RLIMIT_CORE, 0)]:
        resource.setrlimit(key, (amount, amount))
    sys.path.insert(0, "/src")
    from ozma_sdk.ozmapack import CHUNK, GROUP_LEAF, PAGE
    from ozma_sdk.ozmapack_dependencies import Pin
    from ozma_sdk.ozmapack_sparse_estimate import SparseRebuildEstimate, estimate_sparse_rebuild
    from test_ozmapack_layouts import MemoryPack

    # Measure only the two property evaluations on genuine detached plans.
    with MemoryPack() as pack:
        with pack.workspace(expected=pack.head) as stage:
            initial = stage.put("x", b"")
        with pack.workspace(expected=pack.head) as stage:
            revision = stage.paged_truncate("x", 16 << 20, expected=initial, max_nodes=32768, max_edges=262144)
        pin = Pin(pack.head, "x", "native", revision)
        plans = [estimate_sparse_rebuild(pack, pack.id, pin, layout="paged", operation="sparse_write",
                                         max_nodes=32768, max_edges=262144, offset=PAGE - 1, length=size)
                 for size in (1, 1 << 16, 1 << 20, 8 << 20)]
    costs = []
    for plan in plans:
        reads, size = plan.writer_leaf_reads, plan.writer_leaf_bytes
        assert reads == (PAGE - 2 + plan.length) // PAGE + 1 and size == reads * PAGE
        peaks = []
        for _ in range(5):
            gc.collect()
            tracemalloc.start()
            observed = plan.writer_leaf_reads, plan.writer_leaf_bytes
            peaks.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
            assert observed == (reads, size)
        costs.append(dict(reads=reads, size=size, median_peak=median(peaks)))

    # This separate comparison tests more geometry combinations using
    # data-only records. It does not exercise the writer or factory.
    rows = []
    for layout, unit in (("paged", PAGE), ("stream", CHUNK), ("grouped", GROUP_LEAF)):
        sizes = (0, 1, unit - 1, unit, unit + 1, 2*unit - 1, 2*unit, 2*unit + 1, 64*unit + 5, (1 << 48) + 11)
        for old in sizes:
            source = SimpleNamespace(logical_bytes=old)

            def sample(operation, offset, length, result):
                record = SparseRebuildEstimate(source, layout, operation, offset, length, result, 0, 0, 0, 0, 0)
                rows.append([layout, old, operation, offset, length, result, record.writer_leaf_reads,
                             record.writer_leaf_bytes])

            for size in sizes:
                if size != old:
                    sample("truncate", None, None, size)
            for start in sorted(set(sizes) | {max(0, old-1), old+1, old+unit}):
                for length in (1, 2, unit-1, unit, unit+1, 2*unit + 7):
                    sample("sparse_write", start, length, max(old, start + length))
                    if start < old:
                        sample("punch", start, length, old)
    print(json.dumps(dict(costs=costs, geometries=len(rows),
                          results_sha256=hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest())))


if __name__ == "__main__":
    run()
