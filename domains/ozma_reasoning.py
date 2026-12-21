"""Restore trusted Ozma profile checkpoints and compare their findings using seeded analogy."""

import hashlib
import json
from pathlib import Path


def restore(result):
    from substrate_rs import _native

    graph = result['native_graph']
    if result['engine'] != 'ocelot:ozma/1' or len(graph['nodes']) > 4096 or len(graph['edges']) > 16384:
        raise ValueError('unsupported profile checkpoint')
    if [n['id'] for n in graph['nodes']] != list(range(len(graph['nodes']))) or graph['next_id'] != len(
        graph['nodes']
    ):
        raise ValueError('invalid native node IDs')
    substrate = _native.Substrate()
    substrate.graph_from_dict(graph)
    if substrate.graph_to_dict() != graph:
        raise ValueError('native checkpoint did not round trip')
    return substrate


def analogies(left, right):
    """Use a separate seeded substrate; input nodes cannot introduce executable rules."""
    from substrate_rs import _native
    from domains.analogy_search import find_analogies

    runtime = _native.Substrate()
    agent = runtime.add_node('Agent', {})
    seed_pins = {}
    for name in ('shape_vocabulary', 'analogy_search'):
        data = (Path(__file__).resolve().parents[1] / 'seeds' / (name + '.json')).read_bytes()
        seed_pins[name] = hashlib.sha256(data).hexdigest()
        summary = runtime.load_seed_manifest(json.loads(data), agent)
        if summary.get('rules_skipped') or summary.get('reflexes_skipped'):
            raise ValueError('incomplete seed installation')
    for field, result in [('before', left), ('after', right)]:
        if len(result['findings']) > 64:
            raise ValueError('narrow the investigation before comparing')
        saved = restore(result)
        mt = runtime.add_node('Microtheory', {'name': field})
        for node in saved.nodes('OzmaFinding'):
            attrs = saved.node(node)['attrs']
            item = result['findings'][attrs['ordinal']]
            if attrs['kind'] != item['kind'] or attrs['status'] != item['status']:
                raise ValueError('inconsistent finding')
            concept = runtime.add_node('Concept', {'name': item['id'], 'category': attrs['kind']})
            runtime.add_edge_unchecked(mt, 'has_concept', concept)
            for rel in item['relations']:
                target = runtime.add_node('Target', {'name': rel})
                runtime.add_edge_unchecked(concept, 'about', target)
    pairs = []
    for match in find_analogies(runtime, 'before', ['after'], order_n=4):
        a, b = [match[k].split('::')[-1] for k in ('source_concept', 'target_concept')]
        pairs.append({'source': a, 'target': b, 'status': 'hypothesis'})
    return {'seeds': seed_pins, 'analogies': pairs, 'native_graph': runtime.graph_to_dict()}
