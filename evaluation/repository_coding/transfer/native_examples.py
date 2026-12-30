"""Fixed demonstrations for the iterator study, never generated from a target."""
from contextlib import closing

from substrate.world_adapter import WorldAdapter
from ..compare_lessons import teach as teach_calls
from ..field_transfer import teach_substitutions


EXAMPLES = (
    ("parameters/*", "def {title}(payload, {x}=False):\n    return payload\n",
     "{x}=False", "{x}=None", "absent {x}"),
    ("if_statement/*", "def {title}({x}):\n    if hasattr({x}, '{y}'):\n        return 1\n",
     "hasattr({x}, '{y}')", "getattr({x}, '{y}', None)", "optional {x} {y}"),
    ("return_statement/*", "def {title}({x}, {y}, {z}):\n    return chain(*map({x}, {y}, repeat({z})))\n",
     "chain(*map({x}, {y}, repeat({z})))", "chain.from_iterable(map({x}, {y}, repeat({z})))",
     "stream {x} on {y} in {z}"),
    ("if_statement.consequence/*", "def {title}({x}):\n    if ready:\n        yield list({x})\n        return\n",
     "yield list({x})", "yield from filter(None, [list({x})])", "nonempty {x}"),
    ("while_statement.body/*", "def {title}({x}, {y}):\n    while True:\n        yield {x}\n        {x} = {y}({x})\n",
     "{x} = {y}({x})", "try:\n            {x} = {y}({x})\n        except StopIteration:\n            break",
     "stop on {y} after {x}"),
)
WORDS = (dict(title="query", x="page", y="length", z="size"),
         dict(title="search", x="entry", y="read", z="limit"))


def teach(state):
    with closing(WorldAdapter(seeds=())) as w:
        for unit, before, old, new, phrase in EXAMPLES:
            lesson = None
            for words in WORDS:
                record = w.preview_working_edits(
                    "lesson.py", before.replace(old, new).format(**words), parent=before.format(**words),
                    instruction=phrase.format(**words), unit=unit, within=True, lesson_id=lesson)
                lesson, = record["lesson_ids"]
            if record["pattern"] != "supported":
                raise ValueError("incomplete teaching")
        teach_calls(w)
        teach_substitutions(w, vary_quotes=True)
        w.save(state)
