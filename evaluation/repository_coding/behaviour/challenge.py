"""Probe passing alternatives and a regressing patch after the first comparison.

These checks were designed after seeing solutions. They test disagreement,
never promote a patch to the original automatic score.
"""
import argparse
from pathlib import Path

from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade as patches
from ..transfer.sibling_history import observe, results
from . import cases, grade, large, submit
from .collection_probes import DEVELOPMENT as COLLECTION_EXTRA, PROBES as COLLECTIONS
from .cross_probes import EXTRA
from .library_probes import DEVELOPMENT as LIBRARY_EXTRA, PROBES as LIBRARY

PROBES = {
    "b3c9b00aaab32ed74e5be79bf5960772d3e63467": """
import networkx as nx


def test_first_edge_present_in_own_view():
    graph = nx.Graph()
    graph.add_edge(0, 1)
    assert (0, 1) in graph.edges


def test_nonnumeric_endpoints():
    graph = nx.Graph()
    graph.add_edge('left', 'right')
    assert graph.edges == graph.copy().edges
""",
    "c70ef2a552438ab2b6af2749cb42f4897f459fe9": """
import networkx as nx


def test_callable_sees_edge_on_search_and_confirmation():
    visited = []
    graph = nx.DiGraph()
    graph.add_edge('v', 'v', cost=-3)

    def weight(start, end, data):
        assert start == end == 'v'
        assert data is graph[start][end]
        visited.append(data['cost'])
        return data['cost']

    assert nx.find_negative_cycle(graph, 'v', weight=weight) == ['v', 'v']
    assert len(visited) >= 2


def test_parallel_loops():
    graph = nx.MultiDiGraph()
    graph.add_edge(5, 5, cost=3)
    graph.add_edge(5, 5, cost=-1)
    assert nx.find_negative_cycle(graph, 5, weight='cost') == [5, 5]
""",
    "dde1c9e22bf3ea872c882b417418099435d14be8": """
from itertools import combinations, combinations_with_replacement
import networkx as nx


def test_each_pair_has_a_shared_ancestor_when_possible():
    vertices = (-1, 0, 1, 2)
    edges = list(combinations(vertices, 2))
    for mask in range(1 << len(edges)):
        graph = nx.DiGraph()
        graph.add_nodes_from(vertices)
        graph.add_edges_from(e for i, e in enumerate(edges) if mask & (1 << i))
        result = dict(nx.all_pairs_lowest_common_ancestor(graph))
        ancestors = {v: nx.ancestors(graph, v) | {v} for v in vertices}
        for u, v in combinations_with_replacement(vertices, 2):
            shared = ancestors[u] & ancestors[v]
            answer = result.get((u, v), result.get((v, u)))
            if shared:
                assert answer in shared
            else:
                assert answer is None


def test_a_vertex_is_its_own_lowest_ancestor():
    graph = nx.DiGraph()
    graph.add_nodes_from((-1, 0, 1, 2))
    graph.add_edges_from([(-1, 2), (0, 1), (1, 2)])
    result = dict(nx.all_pairs_lowest_common_ancestor(graph))
    assert result[(2, 2)] == 2
""",
    "139259c6c5479b35ddde9318203ae715b25a3192": """
from networkx.algorithms.isomorphism import ISMAGS
import networkx as nx


def test_two_edge_kinds_one_node_kind():
    graph = nx.Graph()
    graph.add_edge(0, 1, color='a')
    graph.add_edge(1, 2, color='b')
    match = ISMAGS(graph, graph.copy(), edge_match=lambda x, y: x == y)
    assert match.is_isomorphic()


def test_extra_node_color():
    graph = nx.Graph()
    graph.add_node(1, color='a')
    graph.add_node(2, color='b')
    single = nx.Graph()
    single.add_node(3, color='b')
    match = ISMAGS(graph, single, node_match=lambda x, y: x == y)
    assert list(match.find_isomorphisms()) == [{2: 3}]
""",
    "f8fbb41e4134f460d2d5ac67088596bdfacf7cc8": """
from pydash import join


class OnlyIterable:
    def __bool__(self):
        raise AssertionError('not a truth value')

    def __iter__(self):
        yield 'salt'
        yield 'pepper'


class FalseIterable(OnlyIterable):
    def __bool__(self):
        return False


def test_no_truth_check():
    assert join(OnlyIterable(), '/') == 'salt/pepper'


def test_falsy_contents():
    assert join(FalseIterable(), '/') == 'salt/pepper'


def test_none():
    assert join(None, '/') == ''
""",
    "d0a00fb86062f1b80f0f256fef3b9ff46f6d9bd6": """
from pydash import sample_size


def test_zero_is_a_count():
    assert sample_size(['only'], 0) == []


def test_none_is_default():
    assert sample_size(['only'], None) == ['only']


def test_fewer_than_requested():
    assert sorted(sample_size(['a', 'b'], 10)) == ['a', 'b']
""",
    "609cabe932a1ea1423b24568644945abb1b8bb84": """
from boltons.setutils import IndexedSet


def test_item_after_gap():
    items = IndexedSet(range(32))
    items.remove(4)
    assert items[8] == 9
""",
    "8c3fc2850693eacd2f2f8c95e7581adbb65b1269": """
from boltons.strutils import pluralize


def test_other_final_consonant():
    assert pluralize('cat') == 'cats'
""",
    "25e8d6b18ecba58d358c8f46a5cea554f99bdfb2": """
from boltons.listutils import BarrelList


def test_second_segment():
    items = BarrelList()
    items.lists = [[0, 1, 2], [3, 4, 5]]
    items.insert(4, 'A')
    assert list(items) == [0, 1, 2, 3, 'A', 4, 5]
""",
    "467fb8dfa466b2bf7daa678f6829fb01ec8fe840": """
import pytest
from click.testing import CliRunner


class MissingDefault(CliRunner):
    def get_default_prog_name(self, cli):
        raise RuntimeError('no name')


class Command:
    def main(self, *args, **kwargs):
        pass


def test_runner_default_failure_escapes():
    with pytest.raises(RuntimeError, match='no name'):
        MissingDefault().invoke(Command())
""",
    "d251cb0abc9b0dbda2402d4d831c18718cfb51bf": """
from click.types import ParamType


class Dynamic(ParamType):
    calls = 0

    @property
    def name(self):
        self.calls += 1
        return str(self.calls)


def test_property_read_once():
    assert Dynamic().to_info_dict()['name'] == '1'


def test_property_read_twice():
    assert Dynamic().to_info_dict()['name'] == '2'
""",
}


def check(case, files, probe):
    if isinstance(case, large.Batched):
        with case._stage(files, {"test_additional.py": probe}) as checks:
            return results(checks.measure())
    with observe(files, {"test_additional.py": probe}, "pytest", case.root) as checks:
        return results(checks.measure())


def compare(libraries, selection, revised, calibration, *, development=False, examples=None):
    rows, key = submit.selection(selection, calibration)
    require(examples is None or (development and examples in ("records", "assertions")),
            "reading test source is a separate development condition")
    role, mode = (examples, examples) if examples else ("revised", "public")
    require(not development or key in (submit.CROSS, submit.GENERAL, submit.COLLECTIONS),
            "additional controls require the cross-package or later library selection")
    if key == submit.COLLECTIONS:
        probes = {**COLLECTIONS, **COLLECTION_EXTRA} if development else COLLECTIONS
    elif key == submit.GENERAL:
        probes = {**LIBRARY, **LIBRARY_EXTRA} if development else LIBRARY
    else:
        probes = {**PROBES, **EXTRA} if development else PROBES
    entries, metadata = grade.verify(revised, rows["cases"], role, key)
    items = []
    for row, entry in zip(rows["cases"], entries, strict=True):
        if row["id"] not in probes:
            continue
        case = submit.load(libraries, row)
        record = grade.read(revised, entry, row, mode, role)
        edit = patches.patch(case.files, record["answer"])
        probe = probes[row["id"]]
        variants = dict(parent=case.files, reference=cases.reference(libraries, row, case))
        if edit is None:
            require(development and record["answer"]["status"] == "needs_clarification",
                    "expected a confirmed patch or an explicit development refusal")
        else:
            variants["candidate"] = {**case.files, edit["path"]: edit["updated"]}
        observations = {label: check(case, files, probe) for label, files in variants.items()}
        require(all(set(v) == set(observations["reference"]) for v in observations.values()),
                "unexpected extra test selection")
        items.append(dict(id=row["id"], additional_sha256=sha(probe.encode()), observations=observations,
                          patch_sha256=sha(record["answer"]["patch"].encode()) if edit else None))
        if development:
            items[-1]["status"] = record["answer"]["status"]
    counts = {submit.CROSS: 4, submit.LARGE: 2, submit.SELECTION: 3, submit.CALIBRATION: 2, submit.GENERAL: 4,
              submit.COLLECTIONS: 1}
    expected = {submit.CROSS: 10, submit.GENERAL: 11, submit.COLLECTIONS: 12} if development else counts
    require(len(items) == expected[key], "wrong challenge set")
    schema = "ocelot.behaviour.challenge.development.v1" if development else "ocelot.behaviour.challenge.v1"
    if examples:
        schema = f"ocelot.behaviour.challenge.{examples}.v1"
    return dict(schema=schema, calibration=calibration,
                submissions_sha256=metadata["submissions_sha256"], probes=items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("libraries", "selection", "revised", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--calibration", action="store_true")
    parser.add_argument("--examples", choices=("records", "assertions"),
                        help="Challenge the example-reading arm of a paired study.")
    parser.add_argument("--development", action="store_true",
                        help="Include the additional development examples and report refusals separately.")
    args = parser.parse_args()
    print(write(args.output, compare(args.libraries, args.selection, args.revised, args.calibration,
                                     development=args.development, examples=args.examples)))


if __name__ == "__main__":
    main()
