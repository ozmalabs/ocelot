"""Restore trusted Ozma profile checkpoints and compare their findings using seeded analogy."""

import hashlib
import json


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


def _checked_findings(result, saved):
    """Match each assessed finding once to its ordered native witnesses."""
    findings = result['findings']
    nodes = list(saved.nodes('OzmaFinding'))
    if len(nodes) != len(findings):
        raise ValueError('inconsistent finding count')
    witnesses = {n: {} for n in nodes}
    for edge in result['native_graph']['edges']:
        if edge['src'] in witnesses:
            links = witnesses[edge['src']]
            if edge['type'] in links:
                raise ValueError('duplicate finding witness')
            links[edge['type']] = result['native_graph']['nodes'][edge['tgt']]['attrs'].get('resource')
    seen = set()
    for node in nodes:
        attrs = saved.node(node)['attrs']
        index = attrs.get('ordinal')
        if type(index) is not int or not 0 <= index < len(findings) or index in seen:
            raise ValueError('invalid finding ordinal')
        seen.add(index)
        item = findings[index]
        if not isinstance(item.get('id'), str) or not item['id'] or '::' in item['id']:
            raise ValueError('compare assessed findings with IDs')
        if any(not item.get(k) or attrs.get(k) != item[k] for k in ('kind', 'status')):
            raise ValueError('inconsistent finding')
        premises = item.get('premises')
        if not isinstance(premises, list) or witnesses[node] != {
            f'premise_{i}': resource for i, resource in enumerate(premises)
        }:
            raise ValueError('inconsistent finding witnesses')
        yield item


def analogies(left, right):
    """Use a separate seeded substrate; input nodes cannot introduce executable rules."""
    from substrate_rs import _native
    from substrate.boot_core import load_seeds_into
    from substrate.seed_installation import fingerprint
    from substrate.seed_loader import SEED_DIR
    from domains.analogy_search import ANALOGY_SEEDS, find_analogies

    runtime = _native.Substrate()
    agent = runtime.add_node('Agent', {})
    installed = load_seeds_into(runtime, agent, ANALOGY_SEEDS)
    seed_pins = {}
    for name, receipt in installed.items():
        data = (SEED_DIR / (name + '.json')).read_bytes()
        if fingerprint(json.loads(data)) != runtime.node(receipt)['attrs']['manifest_digest']:
            raise ValueError('analogy seed changed during comparison')
        seed_pins[name] = hashlib.sha256(data).hexdigest()
    for field, result in [('before', left), ('after', right)]:
        if len(result['findings']) > 64:
            raise ValueError('narrow the investigation before comparing')
        saved = restore(result)
        mt = runtime.add_node('Microtheory', {'name': field})
        for item in _checked_findings(result, saved):
            concept = runtime.add_node('Concept', {'name': item['id'], 'category': item['kind']})
            runtime.add_edge_unchecked(mt, 'has_concept', concept)
            for rel in item['relations']:
                target = runtime.add_node('Target', {'name': rel})
                runtime.add_edge_unchecked(concept, 'about', target)
    pairs = []
    for match in find_analogies(runtime, 'before', ['after'], order_n=4):
        a, b = [match[k].split('::')[-1] for k in ('source_concept', 'target_concept')]
        pairs.append({'source': a, 'target': b, 'status': 'hypothesis'})
    return {'seeds': seed_pins, 'analogies': pairs, 'native_graph': runtime.graph_to_dict()}
