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
