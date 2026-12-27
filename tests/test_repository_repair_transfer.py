"""Learn a restricted return expression from a separately checked proposal."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import verify_proposal
from domains.repository_examples import example_checks
from scripts import ocelot_code as cli

pytestmark = pytest.mark.skipif(not (coding._ENGINE.is_file() and shutil.which("bwrap")
                                    and Path("/usr/bin/python3").is_file()), reason="needs local coding observer")

ORIGINAL = {"pages.py": "def pages(size, width):\n    return size // width\n"}
TICKET = "Replace `size // width` with `(size + width - 1) // width`."
TESTS = """import unittest
from pages import pages

class TestPages(unittest.TestCase):
    def test_remainder(self):
        self.assertEqual(pages(8, 3), 3)

    def test_exact(self):
        self.assertEqual(pages(6, 3), 2)

    def test_floor(self):
        self.assertEqual(pages(7, 3), 2)
"""
TARGET = {"bins.py": "def bins(items, capacity):\n    return items // capacity\n"}
EXAMPLES = {"function": "bins.bins", "examples": [
    {"args": [7, 3], "expected": 3},
    {"args": [15, 5], "expected": 3},
    {"args": [0, 8], "expected": 0},
    {"args": [1, 8], "expected": 1},
]}
METHODS = ["cases.TestPages.test_remainder", "cases.TestPages.test_exact"]


def origin(world, tmp_path, methods=METHODS):
    result = world.repair_code_change(TICKET, ORIGINAL)
    checks = tmp_path / "cases.py"
    checks.write_text(TESTS)
    request = result["request_id"]
    receipt = verify_proposal(world, request, result, ORIGINAL, methods, test_files=[checks])
    return result, receipt


def attempt(world, request, sources=TARGET, contract=EXAMPLES):
    with example_checks(sources, contract) as checks:
        return world.repair_code_change("Account for partial containers.", sources, checks=checks, repair_from=request)


def prior(result):
    return [n for n in result["native_graph"]["nodes"] if n["type"] == "CodePriorRepair"]


def test_transfer_rebinds_positions_but_observation_can_defeat_the_pattern(tmp_path):
    from substrate.world_adapter import WorldAdapter
    from substrate_rs import NodeID

    with closing(WorldAdapter(seeds=())) as world:
        source, verified = origin(world, tmp_path)
        assert verified["status"] == "improved" and verified["preserved"] == 1
        key = source["request_id"]
        with example_checks(TARGET, EXAMPLES) as checks:
            ordinary = world.repair_code_change("Account for partial containers.", TARGET, checks=checks)
        assert ordinary["status"] == "needs_clarification"
        response = attempt(world, key)
        assert response["status"] == "proposed" and response["public_checks"] == "improved_twice"
        assert response["consulted_repair"] == key and len(prior(response)) == 1
        assert "return (items + capacity - 1) // capacity" in response["patch"]
        assert "width" not in response["patch"] and "size" not in response["patch"]
        assert world.inner.has_edge(NodeID(response["request_id"]), "consulted_repair", NodeID(key))
        remainder = {**EXAMPLES, "examples": [
            {"args": [7, 3], "expected": 1}, {"args": [15, 5], "expected": 0},
            {"args": [0, 8], "expected": 0}, {"args": [1, 8], "expected": 1}]}
        other = attempt(world, key, contract=remainder)
        assert prior(other) and "items + capacity" not in other["patch"]
        assert other["status"] == "proposed" and "items % capacity" in other["patch"]
        for text in [
            "def bins(items, capacity):\n    return capacity // items\n",
            "def bins(items, capacity):\n    current = items\n    return current // capacity\n",
            "def bins(items, capacity):\n    return items // items\n",
        ]:
            assert not prior(attempt(world, key, {"bins.py": text}))
        failed_only = {**EXAMPLES, "examples": EXAMPLES["examples"][:1]}
        assert not prior(attempt(world, key, contract=failed_only))


def test_reported_result_alone_or_a_later_regression_cannot_be_reused(tmp_path):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as world:
        source, verified = origin(world, tmp_path)
        key = source["request_id"]
        copy = world.repair_code_change(TICKET, ORIGINAL)
        copied = world.record_code_checks(copy["request_id"], **verified["observations"])
        assert copied["status"] == "improved"
        with pytest.raises(ValueError, match="verify the reviewed repair"):
            attempt(world, copy["request_id"])
        with pytest.raises(ValueError, match="fresh checks"):
            world.repair_code_change("Transfer", TARGET, repair_from=key)
        with pytest.raises(ValueError, match="unknown coding request"):
            attempt(world, 999999)
        negative = verify_proposal(world, key, source, ORIGINAL,
                                   [*METHODS, "cases.TestPages.test_floor"], test_files=[tmp_path / "cases.py"])
        assert negative["status"] == "regressed"
        with pytest.raises(ValueError, match="conflicting"):
            attempt(world, key)


def test_preserved_control_and_unaltered_pattern_are_required(tmp_path):
    from substrate.world_adapter import WorldAdapter
    from substrate_rs import NodeID

    with closing(WorldAdapter(seeds=())) as world:
        source, receipt = origin(world, tmp_path, methods=METHODS[:1])
        assert receipt["status"] == "improved" and not receipt["preserved"]
        key = source["request_id"]
        with pytest.raises(ValueError, match="passing control"):
            attempt(world, key)
        verify_proposal(world, key, source, ORIGINAL, METHODS, test_files=[tmp_path / "cases.py"])
        token, = world.inner.neighbours(NodeID(key), "illustrates")
        world.inner.set_attr(token, "pattern", "{}")
        with pytest.raises(ValueError, match="provenance"):
            attempt(world, key)


def test_cli_transfer_through_two_restarts_requires_a_verified_request(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter
    from substrate_rs import NodeID

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "bins.py").write_text(TARGET["bins.py"])
    for args in (["init", "-q"], ["add", "bins.py"], ["-c", "user.name=Fixture",
                  "-c", "user.email=fixture@example.org", "-c", "commit.gpgsign=false", "commit", "-qm", "add"]):
        subprocess.run(["git", "-C", repo, *args], check=True)
    previous = tmp_path / "before"
    with closing(WorldAdapter(seeds=())) as world:
        source, _ = origin(world, tmp_path)
        world.save(previous)
    spec = tmp_path / "examples.json"
    spec.write_text(json.dumps(EXAMPLES))
    key = source["request_id"]
    current = tmp_path / "after"
    inputs = ["--root", str(repo), "--repair", "--ticket", "Account for partial containers.",
              "--repair-from", str(key)]
    for bad in (inputs, [*inputs, "--load-session", str(previous)],
                [*inputs, "--repair-examples", str(spec)]):
        with pytest.raises(SystemExit):
            cli.main(bad)
    capsys.readouterr()
    assert cli.main([*inputs, "--json", "--load-session", str(previous), "--save-session", str(current),
                     "--repair-examples", str(spec), "--explain"]) == 0
    io = capsys.readouterr()
    result = json.loads(io.out)
    assert result["status"] == "proposed" and "verified request" in io.err
    assert (repo / "bins.py").read_text() == TARGET["bins.py"]
    with closing(WorldAdapter.load(current)) as restored:
        assert restored.inner.has_edge(NodeID(result["request_id"]), "consulted_repair", NodeID(key))
        with pytest.raises(ValueError, match="verify the reviewed repair"):
            attempt(restored, result["request_id"])


def test_cli_labelled_review_permits_reuse_until_a_later_counterexample(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    repo = tmp_path / "source"
    repo.mkdir()
    (repo / "pages.py").write_text(ORIGINAL["pages.py"])
    for args in (["init", "-q"], ["add", "pages.py"], ["-c", "user.name=Fixture",
                 "-c", "user.email=fixture@example.org", "-c", "commit.gpgsign=false", "commit", "-qm", "pages"]):
        subprocess.run(["git", "-C", repo, *args], check=True)
    before, checked, blocked = (tmp_path / name for name in ("before", "checked", "blocked"))
    root = ["--root", str(repo)]
    assert cli.main([*root, "--ticket", TICKET, "--repair", "--save-session", str(before), "--json"]) == 0
    proposal = tmp_path / "proposal.json"
    proposal.write_text(capsys.readouterr().out)
    result = json.loads(proposal.read_bytes())
    request = result["request_id"]
    spec = tmp_path / "review.json"
    labels = [{"args": [8, 3], "expected": 3}, {"args": [6, 3], "expected": 2}]
    review = ["--record-checks", str(request), "--proposal-json", str(proposal), "--verify-examples", str(spec)]
    (repo / "pages.py").write_text("raise AssertionError('uncommitted')\n")
    spec.write_text(json.dumps({"function": "pages.pages", "examples": labels}))
    assert cli.main([*root, *review, "--load-session", str(before), "--save-session", str(checked)]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "improved" and receipt["commit"] == result["commit"]
    assert receipt["fixed"] == ["example_0"] and receipt["preserved"] == 1
    with closing(WorldAdapter.load(checked)) as restored:
        assert prior(attempt(restored, request))
    labels.append({"args": [7, 3], "expected": 2})
    spec.write_text(json.dumps({"function": "pages.pages", "examples": labels}))
    assert cli.main([*root, *review, "--load-session", str(checked), "--save-session", str(blocked)]) == 2
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "regressed" and receipt["regressed"] == ["example_2"]
    with closing(WorldAdapter.load(blocked)) as restored:
        with pytest.raises(ValueError, match="conflicting"):
            attempt(restored, request)


def test_saved_types_and_guards_survive_a_restart_without_moving_the_prologue(tmp_path):
    from substrate.world_adapter import WorldAdapter

    typed = {"pages.py": """def pages(size: int, width: int) -> int:
    "Number of pages, including the partial page."
    if width < 1:
        raise ValueError('width')
    return size // width
"""}
    target = '''def bins(items: int, capacity: int) -> int:
    """Length in bins.
    The capacity is uniform."""
    # Clients do their own validation too.
    if capacity <= 0:
        raise ValueError("empty")
    if items < 0:
        raise ValueError
    return items // capacity
'''
    tests = tmp_path / "cases.py"
    tests.write_text(TESTS)
    checkpoint = tmp_path / "graph"
    with closing(WorldAdapter(seeds=())) as author:
        source = author.repair_code_change(TICKET, typed)
        key = source["request_id"]
        receipt = verify_proposal(author, key, source, typed, METHODS, test_files=[tests])
        assert receipt["status"] == "improved"
        author.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as reader:
        result = attempt(reader, key, {"bins.py": target})
        assert len(prior(result)) == 1 and result["public_checks"] == "improved_twice"
        assert result["revisions"][0]["updated"] == target.replace(
            "items // capacity", "(items + capacity - 1) // capacity")
        for variant in [
            target.replace("capacity: int", "capacity: float"),
            target.replace("-> int", "-> bool"),
            target.replace("capacity: int", "capacity: int = 3"),
            target.replace('raise ValueError("empty")', 'capacity = 1'),
            target.replace("raise ValueError\n", "return 0\n"),
            target.replace("if items < 0:", "if (items := items) < 0:"),
        ]:
            assert not prior(attempt(reader, key, {"bins.py": variant})), variant
