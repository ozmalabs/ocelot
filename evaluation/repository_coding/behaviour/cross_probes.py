"""Extra controls after the second development replay.

The iterator and mutation observations distinguish lazy behavior from
snapshotting. Neither is a requirement of the historical ticket.
"""

EXTRA = {
    "39e7c833e9c8711a49d6d710f7e3ee5cf2effbbe": """
import pytest
from marshmallow import ValidationError
from marshmallow.validate import URL


def test_mixed_case_and_repeated_prefix():
    check = URL(schemes={'file'}, require_tld=False)
    for item in ('fILe:///Big/Name', 'FILE:///DATA/file:///Name', 'file:///Data'):
        assert check(item) == item


def test_unrelated_scheme_still_rejected():
    with pytest.raises(ValidationError):
        URL(schemes={'file'}, require_tld=False)('MAIL:///Test')
""",
    "5cfb44f7afa9b46a863e501f817e12a572eca94b": """
import pytest
import networkx as nx


def test_reject_directed_multigraph():
    graph = nx.MultiDiGraph()
    graph.add_edge(1, 2)
    with pytest.raises(nx.NetworkXNotImplemented):
        list(nx.find_cliques_recursive(graph))


def test_retain_disconnected_cliques():
    graph = nx.Graph()
    graph.add_edge('a', 'b')
    graph.add_node('c')
    assert set(map(frozenset, nx.find_cliques_recursive(graph))) == {frozenset('ab'), frozenset('c')}
""",
    "d475ffe7b24633934b5e566974fe7e72a9400cf4": """
import networkx as nx
from networkx.algorithms.community import greedy_modularity_communities


def test_weighted_pairs_with_nonconsecutive_labels():
    graph = nx.Graph()
    graph.add_edge(9, 4, cost=5)
    graph.add_edge(21, 12, cost=2)
    assert set(greedy_modularity_communities(graph, weight='cost')) == {
        frozenset((9, 4)), frozenset((21, 12))}


def test_positions_are_valid_but_name_different_nodes():
    graph = nx.Graph()
    graph.add_nodes_from([0, 3, 2, 1])
    graph.add_edge(0, 1)
    graph.add_edge(2, 3)
    assert set(greedy_modularity_communities(graph)) == {
        frozenset((0, 1)), frozenset((2, 3))}
""",
    "65374df0c31cdc45acc4435741779298201306a2": """
from marshmallow.validate import OneOf


def test_pad_but_never_invent_choices():
    for n in range(5):
        for m in range(6):
            choices = list(range(n))
            labels = ['title-' + str(i) for i in range(m)]
            field = OneOf(choices, labels=labels)
            assert list(field.options()) == [
                (str(i), labels[i] if i < m else '') for i in choices
            ]


def test_value_callback_only_for_choices():
    seen = []
    def name(choice):
        seen.append(choice)
        return choice
    options = OneOf([1], labels=['one', 'extra']).options(name)
    assert seen == []
    assert list(options) == [(1, 'one')]
    assert seen == [1]


def test_read_secondary_only_on_demand():
    # The constructor separately iterates both arguments for display text.
    field = OneOf([7])
    def labels():
        yield 'seven'
        raise ValueError('read past the last choice')
    field.labels = labels()
    assert list(field.options()) == [('7', 'seven')]


def test_observe_label_update_after_creation():
    labels = ['before']
    options = OneOf([7], labels=labels).options()
    labels[0] = 'after'
    assert list(options) == [('7', 'after')]
""",
    "b15b5168d5648e4e33b62b7a316b0d7886f60dcf": """
from itertools import product
import networkx as nx


def test_empty_valid_missing_and_repeated():
    graph = nx.DiGraph()
    edges = {('a', 'b'), ('b', 'c'), ('c', 'a'), ('c', 'c')}
    graph.add_edges_from(edges)
    for length in range(5):
        for path in product('abcd', repeat=length):
            expected = bool(path) and len(set(path)) == len(path) and 'd' not in path
            expected = expected and all(pair in edges for pair in zip(path, path[1:]))
            assert nx.is_simple_path(graph, path) == expected, path


def test_missing_vertex_in_undirected_multigraph():
    graph = nx.MultiGraph()
    graph.add_edge(3, 5)
    graph.add_edge(3, 5)
    assert nx.is_simple_path(graph, (5, 3))
    assert not nx.is_simple_path(graph, (9, 5))
    assert not nx.is_simple_path(graph, (3, 5, 3))
""",
    "fbd96ecfb58b39d0265c6011504a00f1534eb727": """
import pytest
import networkx as nx


def test_present_in_first_graph_only():
    with pytest.raises(nx.NodeNotFound):
        nx.rooted_product(nx.path_graph(3), nx.path_graph(2), 2)


def test_root_present_in_second_graph_only():
    result = nx.rooted_product(nx.path_graph(2), nx.path_graph(3), 2)
    assert result.has_edge((0, 2), (1, 2))
    assert len(result) == 6
""",
}
