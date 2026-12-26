"""Integration contracts for helpers that also serve as standalone scripts."""

import os
from pathlib import Path
import subprocess
import sys


def test_world_helpers_keep_imports_in_the_active_checkout(tmp_path):
    # Simulate another checkout's namespace package ahead of this one.
    old = tmp_path / "scripts"
    old.mkdir()
    (old / "arc_self_report.py").write_text("raise AssertionError('wrong scene helper')")
    root = Path(__file__).resolve().parents[1]
    paths = [str(tmp_path), str(root), str(root / "runners/dsl/python")]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(paths))
    subprocess.run(
        [sys.executable, "-c", """
import sys
from pathlib import Path

original = sys.path.copy()
from scripts import language_test, decode_idr_to_pixels
from scripts import enriched_hvpt_accept, invariant_units_accept, many_settings_hvpt_accept
from scripts import arc_self_report

assert sys.path == original
assert Path(arc_self_report.__file__).resolve() == Path(sys.argv[1]) / 'scripts/arc_self_report.py'
assert callable(arc_self_report.request_scene_view)
""", str(root)],
        env=env, cwd=tmp_path, check=True, timeout=30,
    )


def test_relation_lexicon_reads_signed_and_unsigned_seeds():
    from domains.relation_extractor import load_lexicon

    words = load_lexicon()
    assert words["uses"] == ("uses", 1)
    assert words["lowers"] == ("reduces", -1)


def test_drama_composition_and_merge_preserve_agent_and_patient():
    from domains.drama_syntax import compose, parse, target_of

    claim = compose("serve", "John", "Mary")
    assert parse(claim) == {"predicate": "serve", "agent": "John", "patient": "Mary"}
    assert target_of(claim) == "Mary"
    assert target_of(compose("serve", "Mary", "John")) == "John"


def _assessment(label, ordinals=(0,)):
    from substrate_rs import _native

    graph = _native.Substrate()
    source = graph.add_node("Python", {"resource": "module", "revision": "r1"})
    findings = []
    for number, ordinal in enumerate(ordinals):
        finding = {"kind": "may_affect", "status": "inferred"}
        node = graph.add_node("OzmaFinding", dict(finding, ordinal=ordinal))
        graph.add_edge_unchecked(node, "premise_0", source)
        findings.append(dict(finding, id=f"{label}{number}", premises=["module"],
                             relations=["consumes"]))
    return {"engine": "ocelot:ozma/1", "findings": findings,
            "native_graph": graph.graph_to_dict()}


def test_ozma_restores_ordered_findings_and_keeps_analogies_tentative():
    from domains.ozma_reasoning import analogies

    result = analogies(_assessment("a"), _assessment("b"))
    import hashlib
    from substrate.seed_loader import SEED_DIR, raw_manifest_for

    seeds = ("shape_vocabulary", "qualia_space", "analogy_search")
    assert result["seeds"] == {
        sid: hashlib.sha256((SEED_DIR / (sid + ".json")).read_bytes()).hexdigest()
        for sid in seeds
    }
    nodes = result["native_graph"]["nodes"]
    assert [n["attrs"]["id"] for n in nodes if n["type"] == "Seed"] == list(seeds)
    assert sum(n["type"] == "MetaShape" for n in nodes) == sum(
        n["type"] == "MetaShape" for n in raw_manifest_for("shape_vocabulary")["nodes"]
    )
    assert result["analogies"] == [{"source": "a0", "target": "b0", "status": "hypothesis"}]


def test_ozma_refuses_duplicate_missing_or_mismatched_native_findings():
    import pytest
    from domains.ozma_reasoning import analogies

    good = _assessment("a")
    for ordinals in [(-1,), (0, 0), (1,), (False,)]:
        with pytest.raises(ValueError, match="ordinal"):
            analogies(good, _assessment("b", ordinals))
    missing = _assessment("b")
    missing["findings"].clear()
    with pytest.raises(ValueError, match="count"):
        analogies(good, missing)
    for key, value, reason in (("premises", ["other"], "witnesses"),
                               ("status", "proven", "inconsistent"), ("id", "", "assessed")):
        changed = _assessment("b")
        changed["findings"][0][key] = value
        with pytest.raises(ValueError, match=reason):
            analogies(good, changed)
