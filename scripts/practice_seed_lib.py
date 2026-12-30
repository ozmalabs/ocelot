"""Shared DSL constructors for offline authoring of practice seeds."""
from __future__ import annotations

import json

from scripts.track_i_seed_lib import Append, Eq, IfThenElse, IndexAt, L, Let, V


def at(seq, index):
    return IndexAt(seq, L(index) if isinstance(index, int) else index)


def spelling(text, aliases):
    mapped = {"type": "DictGet", "dict": aliases, "key": text}
    return Let("alias", mapped, IfThenElse(Eq(V("alias"), L(None)), text, V("alias")))


def record(**fields):
    return {"type": "MkDict", "items": [part for key, value in fields.items()
                                         for part in (L(key), value)]}


def get(item, key):
    return {"type": "DictGet", "dict": item, "key": L(key)}


def choose(*branches, default):
    term = default
    for condition, value in reversed(branches):
        term = IfThenElse(condition, value, term)
    return term


def bind(*terms):
    """Nested Let expressions. Each inner binding can see the preceding ones."""
    *bindings, result = terms
    for name, value in reversed(bindings):
        result = Let(name, value, result)
    return result


def concat(a, b):
    return {"type": "Fold", "source": b, "var_name": "cell", "acc_name": "joined",
            "init": a, "body": Append(V("joined"), V("cell"))}


def seed_text(seed):
    """Keep short terms together. Break large expressions at their argument boundaries."""
    def render(value, depth):
        prefix = " " * depth
        if isinstance(value, dict):
            left, right = "{", "}"
            parts = [json.dumps(k) + ": " + render(v, depth + 1) for k, v in value.items()]
        elif isinstance(value, (list, tuple)):
            left, right = "[", "]"
            parts = [render(item, depth + 1) for item in value]
        else:
            return json.dumps(value, ensure_ascii=False)
        text = left
        for i, part in enumerate(parts):
            if i:
                text += ","
                if "\n" in part or len(text.rsplit("\n", 1)[-1]) + len(part) + 2 > 125:
                    text += "\n" + prefix + " "
                else:
                    text += " "
            text += part
        return text + right

    return render(seed, 0) + "\n"
