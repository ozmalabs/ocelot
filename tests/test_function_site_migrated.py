"""Exercise working-file observations, graph-selected edits and independent application."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from substrate.world_adapter import WorldAdapter


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        yield world


def rows(fn, arg="n", values=(-4, -1, 0, 1, 2, 5)):
    return [{"inputs": {arg: x}, "output": fn(x)} for x in values]


def apply_patch(root, patch):
    for flags in (["--check"], []):
        subprocess.run(["git", "apply", *flags, "-"], input=patch.encode(), cwd=root, check=True)


def square_plus_one(x):
    return x * x + 1


def product(y):
    return square_plus_one(y) ** 2


def test_read_confirm_and_reuse_a_file_across_three_processes(tmp_path):
    directory = tmp_path / "source"
    directory.mkdir()
    first = directory / "price.py"
    # A file read never imports or executes its other statements.
    before = "raise RuntimeError('no imports')\n\ndef price(n):\n    return 1 + n * n\n".encode()
    first.write_bytes(before)
    second = directory / "invoice.py"
    original = ("\ufeff# €\r\nprice = 'unchanged'\r\n\r\ndef invoice(q: int, /) -> int:\r\n"
                "    \"\"\"Bill.\"\"\"\r\n    return q  # preserve").encode()
    second.write_bytes(original)

    def command(obj, *more):
        labels = tmp_path / "labels.json"
        labels.write_text(json.dumps(obj))
        result = subprocess.run(
            [sys.executable, "-m", "scripts.ocelot_code", "--root", str(directory),
             "--learn-function", str(labels), "--json", *map(str, more)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=25)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    one, two = tmp_path / "one", tmp_path / "two"
    given = dict(name="price", parameters=["n"], examples=rows(square_plus_one))
    seen = command(given, "--file", first.name, "--save-session", one)
    assert seen["file_status"] == "unchanged" and not seen["patch"]
    assert seen["search"]["halt_reason"] == "observed" and seen["search"]["tested"] == 0
    assert not seen["reusable"] and seen["baseline"]["failed"] == []
    check = command(dict(examples=rows(square_plus_one, values=[3, 7])),
                    "--load-session", one, "--lesson", seen["lesson_ids"][0], "--save-session", two)
    assert check["verification"]["count"] == 8 and check["reusable"]
    request = dict(name="invoice", parameters=["q"], examples=rows(product, "q"))
    cold = WorldAdapter(seeds=())
    with closing(cold):
        assert not cold.learn_function(**request)["source"]
    answer = command(request, "--file", second.name, "--load-session", two)
    assert answer["file_status"] == "preview" and answer["called"] == ["price"]
    assert answer["baseline"]["failed"] == list(range(6))
    assert answer["validation"]["failed"] == []
    assert answer["site"]["sha256"] == hashlib.sha256(original).hexdigest()
    assert original[answer["site"]["start"]:answer["site"]["end"]] == b"q"
    assert first.read_bytes() == before and second.read_bytes() == original
    apply_patch(directory, answer["patch"])
    result = second.read_bytes()
    assert result.startswith(original.split(b"return q")[0] + b"return ")
    assert result.endswith(b"  # preserve") and b"price(" not in result
    ns = {}
    exec(compile(result, second.name, "exec"), ns)
    assert ns["price"] == "unchanged"
    assert all(ns["invoice"](v) == product(v) for v in range(-100, 101))


@pytest.mark.parametrize(("function", "expression"), [
    (lambda n: max(n, 0), "n * n"), (lambda n: min(n, 1), "n - 1"),
    (abs, "min(n, -n)"), (square_plus_one, "max(n, 1)"),
])
def test_inline_min_max_and_negative_operands(agent, tmp_path, function, expression):
    source = f"def price(n):\n    return {expression}\n"
    answer = agent.learn_function("price", ["n"], rows(function), path="rate.py", working=source)
    assert answer["file_status"] == "preview"
    path = tmp_path / "rate.py"
    path.write_text(source)
    apply_patch(tmp_path, answer["patch"])
    ns = {}
    exec(path.read_text(), ns)
    assert all(ns["price"](n) == function(n) for n in range(-25, 25))


@pytest.mark.parametrize("source", [
    "def price(x): return x",
    "def price(n=0): return n",
    "def price(*n): return 0",
    "def price(n, **kw): return n",
    "def price(n): return n\ndef price(n): return 1",
    "def price(n): return n\nprice = 1",
    "def price(n): return n\nif flag: price = 1",
    "def price(n): return n\ndef bind(x=(max := none)): pass",
    "def price(n): return n\n@(price := factory())\ndef tax(): pass",
    "def price(n): return n\nclass Tariff((min := object)): pass",
    "def price(n): return n\ncache = lambda x=(price := None): x",
    "def price(n): return n\nfrom rates import f as max",
    "from rates import *\ndef price(n): return n",
    "def price(n): n += 1; return n",
    "@discount\ndef price(n): return n",
    "def price(n): return n / 3",
    "def price(n): return (n # keep\n + 4)",
    "def price(n): return other(n)",
    "def price(n): return min(n, cap)",
    "def price(n): return True",
    "def price(n): return max(n, n, key=int)",
    "def price(n): return min",
    "def price(n): return",
    "async def price(n): return n",
    "def price(:",
])
def test_refuse_ambiguous_or_unrepresentable_sites_before_recording(agent, source):
    with pytest.raises(ValueError):
        agent.learn_function("price", ["n"], rows(abs), path="rate.py", working=source)
    assert not agent.s.nodes("FunctionPractice")


@pytest.mark.parametrize("path", ["rate.js", "/rate.py", "../rate.py", "a\nb.py", ".git/rate.py"])
def test_reject_invalid_patch_headers(agent, path):
    with pytest.raises(ValueError):
        agent.learn_function("price", ["n"], rows(abs), path=path, working="def price(n): return 0")


def test_rendering_mismatch_withholds_the_whole_edit(agent, monkeypatch):
    from domains import function_site
    monkeypatch.setattr(function_site, "render", lambda *_: "n")
    reply = agent.learn_function("price", ["n"], rows(square_plus_one), path="fee.py",
                                 working="def price(n): return 1")
    assert reply["validation"]["failed"] == []
    assert reply["file_status"] == "render_mismatch" and not reply["patch"]


def test_new_counterexample_uses_the_current_file_and_every_old_observation(agent):
    source = "def price(n): return n\n"
    trial = agent.learn_function("price", ["n"], rows(abs, values=[1, 2, 3]),
                                 path="price.py", working=source)
    assert trial["file_status"] == "unchanged" and not trial["patch"]
    lesson, = trial["lesson_ids"]
    current = "# different snapshot\n" + source
    revised = agent.challenge_function(lesson, rows(abs, values=[-2, -3]),
                                       path="price.py", working=current)
    assert revised["status"] == "revised" and revised["file_status"] == "preview"
    assert revised["baseline"]["failed"] == revised["verification"]["failed"] == [3, 4]
    assert revised["validation"]["count"] == 5
    assert revised["site"]["line"] == 2 and "different snapshot" in revised["patch"]
    conflict = agent.challenge_function(lesson, rows(lambda x: x, values=[-2]),
                                        path="price.py", working=source)
    assert conflict["file_status"] == "withheld" and not conflict["patch"]


def test_unsafe_intermediate_does_not_justify_changing_the_file(agent):
    result = agent.learn_function("price", ["n"], rows(lambda n: 0, values=[0, 2**16]),
                                  path="price.py", working="def price(n): return (n*n)*(n*n)")
    assert result["file_status"] == "outside_range" and not result["patch"]
