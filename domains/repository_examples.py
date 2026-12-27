"""I/O for user-supplied examples of trusted, deterministic Python functions."""

from contextlib import contextmanager
import json
import keyword
from pathlib import Path
import sys
import tempfile

from .repository_checks import RUNNER, SnapshotChecks, python_view, sha


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def simple(value, depth=0):
    if depth > 8:
        return False
    if type(value) is list:
        return len(value) <= 128 and all(simple(v, depth + 1) for v in value)
    if type(value) is dict:
        return len(value) <= 128 and all(type(k) is str and simple(v, depth + 1) for k, v in value.items())
    return value is None or type(value) in (str, bool) or type(value) is int and -(1 << 63) <= value < 1 << 63


def arguments(args):
    return (type(args) is list and len(args) <= 16 and all(simple(v) for v in args)
            and len(encoded(args)) <= 4096)


def validate(contract, sources):
    if (type(contract) is not dict or set(contract) - {"function", "examples", "questions", "nearby", "complete_pairs"}
            or type(contract.get("function")) is not str or type(contract.get("examples")) is not list
            or type(contract.get("complete_pairs", False)) is not bool
            or type(contract.get("nearby", False)) is not bool or type(contract.get("questions", [])) is not list):
        raise ValueError("supply a function, examples, optional questions and Boolean nearby or complete_pairs flags")
    name = contract["function"]
    module, _, _ = name.rpartition(".")
    path = module.replace(".", "/")
    if (not module or len(name) > 255 or not name.isascii()
            or any(not k.isidentifier() or keyword.iskeyword(k) or k.startswith("__") for k in name.split("."))
            or name.split(".")[0] in sys.stdlib_module_names
            or len(sources.keys() & {path + ".py", path + "/__init__.py"}) != 1):
        raise ValueError("choose one local module.function")
    cases = contract["examples"]
    questions = contract.get("questions", [])
    if not 1 <= len(cases) <= 64 or len(questions) > 32:
        raise ValueError("supply 1–64 examples and at most 32 question inputs")
    seen = set()
    for item in cases:
        if (type(item) is not dict or set(item) != {"args", "expected"} or not arguments(item["args"])
                or not simple(item["expected"]) or len(encoded(item["expected"])) > 4096):
            raise ValueError("each example needs an args array and a small expected JSON value")
        key = encoded(item["args"])
        if key in seen:
            raise ValueError("each example needs distinct arguments")
        seen.add(key)
    if not all(arguments(args) for args in questions) or len(encoded(contract)) > 65536:
        raise ValueError("supply small JSON question inputs and at most 64 KiB in total")


def _permitted_pair(cfg, row, source):
    """Check the indices and fields supplied by Rust before invoking the guest."""
    if (not cfg.get("complete_pairs") or type(source) is not dict
            or set(source) != {"template", "base", "argument", "fields"}):
        return False
    examples = cfg["examples"]
    i, j, k, fields = (source[key] for key in ("template", "base", "argument", "fields"))
    if (any(type(n) is not int or not 0 <= n < len(examples) for n in (i, j))
            or type(k) is not int or not 0 <= k < len(row)
            or type(fields) is not list or len(fields) != 2 or any(type(f) is not str for f in fields)):
        return False
    template, base = examples[i]["args"], examples[j]["args"]
    if any(len(a) != len(row) or encoded(a[:k] + a[k + 1:]) != encoded(row[:k] + row[k + 1:])
           for a in (template, base)):
        return False
    pair, single, proposed = template[k], base[k], row[k]
    if (any(type(v) is not list or len(v) != n for v, n in ((pair, 2), (single, 1), (proposed, 2)))
            or encoded(single) != encoded(proposed[:1])):
        return False
    left, right = fields
    for original, reverse in (pair, proposed):
        if type(original) is not dict:
            return False
        x, y = original.get(left), original.get(right)
        if (type(x) not in (int, str) or type(y) is not type(x) or x == y
                or encoded(reverse) != encoded({**original, left: y, right: x})):
            return False
    return {pair[0][left], pair[0][right]} == {proposed[0][left], proposed[0][right]}


class ExampleChecks(SnapshotChecks):
    """Run labelled cases or collect requested outputs. Only Rust chooses inputs."""

    def __init__(self, sources, contract, folder, *, python_root="."):
        local = python_view(sources, python_root)
        validate(contract, local)
        data = encoded(contract)
        self._contract = data
        self.names = [f"example_{i}" for i in range(len(contract["examples"]))]
        self.stage(folder, local)
        self.example_runner = folder / "examples.py"
        self.example_runner.write_bytes(RUNNER.with_name("ocelot_examples.py").read_bytes())
        suite = self.runner.read_bytes() + b"\0" + self.example_runner.read_bytes() + b"\0" + data
        super().__init__(sources, suite, (), python_root=python_root)

    @property
    def contract(self):
        return json.loads(self._contract)

    @property
    def examples(self):
        cfg = self.contract
        inputs = dict(function=cfg["function"], known=[v["args"] for v in cfg["examples"]],
                      known_sha256=sha(encoded(cfg["examples"])), questions=cfg.get("questions", []),
                      nearby=cfg.get("nearby", False))
        if cfg.get("complete_pairs"):
            inputs["complete_pairs"] = True
        return inputs

    def measure(self):
        """Run only the labelled cases on a reviewed snapshot."""
        cfg = self.contract
        return self._execute({"function": cfg["function"], "examples": cfg["examples"]},
                             None, trace=False)

    def observe(self, probe, revision):
        cfg = self.contract
        values = {"function": cfg["function"]}
        if "only" in probe:
            raise ValueError("examples must be checked together")
        if probe["phase"] in ("contrast", "repeat_contrast"):
            args = probe.get("questions")
            sources = probe.get("pair_sources", {})
            permitted = {encoded(v) for v in cfg.get("questions", [])}
            if (revision is None or type(args) is not list or not 1 <= len(args) <= 32
                    or any(not arguments(row) for row in args)
                    or type(sources) is not dict or set(sources) - {str(i) for i in range(len(args))}):
                raise ValueError("unpermitted question inputs")
            for i, row in enumerate(args):
                if str(i) in sources:
                    if not _permitted_pair(cfg, row, sources[str(i)]):
                        raise ValueError("unpermitted pair question")
                elif not cfg.get("nearby") and encoded(row) not in permitted:
                    raise ValueError("unpermitted question inputs")
            values["questions"] = args
        elif "questions" in probe or "pair_sources" in probe:
            raise ValueError("unexpected question inputs")
        else:
            values["examples"] = cfg["examples"]
        return self._execute(values, revision, trace=revision is None)

    def _execute(self, values, revision, *, trace):
        payload = self.folder / "inputs.json"
        payload.write_bytes(encoded(values))
        command = [*self.command(revision), "--ro-bind", str(self.runner), "/check.py",
                   "--ro-bind", str(self.example_runner), "/examples.py", "--ro-bind", str(payload), "/inputs.json",
                   "/usr/bin/python3", "-IBS", "/examples.py", "trace" if trace else "run"]
        return self.guest(command, revision)


@contextmanager
def example_checks(sources, contract, *, python_root="."):
    """Explicit execution for trusted examples only. The source is read-only."""
    with tempfile.TemporaryDirectory(prefix="ocelot-examples-") as folder:
        yield ExampleChecks(sources, contract, Path(folder), python_root=python_root)
