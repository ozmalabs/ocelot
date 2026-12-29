"""Compare explicit and inferred syntax units on the same instructed edits."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, forward_option, prerequisite_checks, taught_words
from .repair.fixtures import write
from .run import require


def exercises():
    for suffix, kind, wrapper in (("py", "call", "%s\n"), ("js", "call_expression", "%s;\n"),
                                  ("rs", "call_expression", "fn main() { %s; }\n")):
        examples = [(f"route {old} through {new}", wrapper % f"{old}({arg})", wrapper % f"{new}({arg})")
                    for old, new, arg in [("send", "post", "user"), ("fetch", "read", "order")]]
        original = wrapper % "add(items[index], size)"
        yield f"callee.{suffix}", kind, examples, "route add through emit", original, original.replace("add", "emit")

    source = "def batch(a, b) -> int:\n    return len(a) + b\n"
    yield ("keyword.py", "function_definition.parameters/default_parameter", prerequisite_checks.keywords(),
           "give batch keyword trace default True", source, source.replace("b)", "b, *, trace=True)"))
    source = "def join(x, y, *, rank: int = None) -> int:\n    return x + y\n"
    yield ("typed.py", "function_definition.parameters/typed_default_parameter", forward_option.declarations(),
           "allow join option offset as float", source,
           source.replace("None)", "None,\n                offset: float = None)"))
    source = "def check(rows):\n    result = client.take(\n        a, b, c)\n    return result\n"
    yield ("forward.py", forward_option.CALL, forward_option.calls(), "forward rows to client.take",
           source, source.replace("c)", "c, rows=rows)"))

    source = "class Cache:\n    def search(self, item):\n        return self.current[item]\n"
    yield ("signature.py", "function_definition.parameters/default_parameter", taught_words.parameters(),
           "let search accept key", source, source.replace("item):", "item, *, key=None):"))
    source = "action=event=>{\n  if(!state)return;\n};\n"
    yield ("guard.js", "if_statement/*", taught_words.guards(), "check state against event field serial",
           source, source.replace("!state", "state?.id!==event.serial"))


def attempt(path, unit, examples, request, source, expected):
    with tempfile.TemporaryDirectory() as tmp:
        saved = Path(tmp) / "taught"
        with closing(WorldAdapter(seeds=())) as teacher:
            first = None
            lesson = None
            for words, old, new in examples:
                given = teacher.preview_working_edits(path, new, parent=old, lesson_id=lesson,
                                                       unit=unit if lesson is None else None, instruction=words)
                require(not given["patch"], "teaching generated an edit")
                if not given["lesson_ids"]:
                    return dict(status=given["pattern"])
                lesson, = given["lesson_ids"]
                if first is None:
                    first = given["unit"]
            teacher.save(saved)
        with closing(WorldAdapter.load(saved)) as world:
            reply = world.preview_working_edits(path, source, instruction=request)
            repeat = world.preview_working_edits(path, expected, instruction=request)
            different = world.preview_working_edits(path, source, instruction="unknown " + request)
        actual = study.apply(dict(working=source, path=path), reply)
        status = "exact" if actual == expected else "withheld" if actual == source else "wrong"
        return dict(unit=first, pattern=given["pattern"], status=status, repeat=bool(repeat["patch"]),
                    unknown=bool(different["patch"]))


def measure():
    results = {}
    for path, unit, examples, *query in exercises():
        pairs = list(examples)
        results[path] = {name: attempt(path, choice, pairs, *query)
                         for name, choice in (("given", unit), ("inferred", "auto"))}
    for arm in ("given", "inferred"):
        print(arm, Counter(r[arm]["status"] for r in results.values()))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(write(args.output, measure()))
