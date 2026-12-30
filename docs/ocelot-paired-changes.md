# Can one example show how two changes depend on one another?

In [the directory comparison](ocelot-directory-history.md), two
Ozagia examples from `48c74712` each introduce a name near the top of
a file and use that name to replace an expression much further down.
At `315e12d4` the existing reader selected a module. Its examples
disagreed about how many fields belonged between the changes. The
graph returned `inconsistent_layout`. The same limitation showed up
on small examples of adding a declaration and changing a call.

## Plan

1. Preserve the result at `315e12d4`. Use older examples, synthetic
   controls and records from outside programming for development.
   Keep the newer directory results closed until the next comparison.
2. In the graph, align the first complete added child with the
   preserved child that follows it. Check whether the remaining
   difference uses one new field introduced by that addition.
3. Use two demonstrations with different material between the changes.
   Require identical changes in both and full reproduction of the
   observed text and groups. Preserve the varying content in a new
   example. Require unique sites and the demonstrated context at both.
4. Check the reader’s independent parse of the result. Test repetition,
   missing sites, conflicting lessons, ambiguity, unrelated text,
   collisions with an existing name, withdrawal and restart.
5. Measure effects with the same two files, request budget, older
   directories and unchanged files. Each matching file counts once.
   Record any change to an unrelated file and any failure to reproduce
   the whole file. Freeze the graph before opening the newer results.

The two examples provide significant information. In this test the
teacher supplies both ends of the change. Nothing establishes that the
new name is available from a package or that the revised call is correct.

## Change both places

In `54a7df4a` the [graph](../scripts/practice_two_changes.py) can
connect an insertion before an existing statement to a replacement
further down the same tree. It uses the intact statement to align
the examples. Exactly one new field with the same kind and spelling
must link the changes. Other fields in the two changes must agree
across demonstrations. The statements between them can vary in
length and content. Each changed span has a limit of 64 fields.
Short matching runs of at most 16 fields around the changes help
locate them in the next file.

Use the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises).
These examples run from the Ocelot checkout. They print a patch
without writing to the source files.

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from substrate.world_adapter import WorldAdapter

def sample(module, name, gap=""):
    return (f"from __future__ import annotations\n\nimport {module}\n\n{gap}"
            f"def emit(q, path):\n    {name} = q.add([path, {module}])\n    return {name}\n")

def revise(source):
    return (source.replace("\n\nimport ", "\n\nfrom ui import post\nimport ")
                  .replace("q.add(", "post(q, "))

before = {"a.py": sample("math", "key"),
          "b.py": sample("os", "work", "level = 0\n\n")}
after = {k: revise(v) for k, v in before.items()}
with TemporaryDirectory() as folder:
    saved = Path(folder) / "lesson"
    with closing(WorldAdapter(seeds=())) as w:
        lesson = w.preview_working_files(after, parents=before, within=True)
        w.save(saved)
    with closing(WorldAdapter.load(saved)) as w:
        fresh = sample("sys", "job", "def first(): return 1\n\n")
        files = {"c.py": fresh, "d.py": fresh.replace("q.add", "q.read")}
        result = w.preview_working_files(files, lesson_ids=lesson["lesson_ids"], within=True)
        assert result["changed"] == ["c.py:1"] and not result["questions"]
        print(result["patch"])
```

The preview adds `from ui import post` and changes `q.add([path, sys])`
to `post(q, [path, sys])`. It leaves the new function `first` in place
and skips the file with `q.read`. The [tests](../tests/test_practice_two_changes_migrated.py)
also check a missing use, two potential uses, a pre-existing name,
conflicting evidence and repetition.

In the Ozagia example at the start of this page, `within=True`
now reproduced `test_json_edit.py` in full. This was **one of four**
remaining small edits. It asked two questions and left the other
471 inputs untouched, including the other three small edits.
The [earlier comparison](../evaluation/reports/ocelot_native_20261229/directory-earlier-paired.json)
includes all 79 pages of the directory. A teacher provided two full
file changes, including the name and the intended use.

## Keep the arguments

In a different Ozagia group (`a12c5027`), two examples added
`root=root` to a call. They agreed on the original arguments.
Should the next edit copy those arguments or retain the values
at the new site? At `54a7df4a` the automatic reading kept the whole
right side of the assignment opaque. Giving a more detailed syntax
hint and answering `carry` could also change the name of the operation
the lesson was meant to match. Eight sites changed in one inspected
page. The answer alone did not identify the intended call.

At `aa521532` the [graph](../scripts/practice_extensions.py) can ask
for a closer look at a single field that changed identically in both
examples. It considers readings up to two levels deeper within the
same range. It keeps a unique shallowest reading if it exposes a
new item among repeated items, preserves all original text and has
a fixed cue outside that role. It retains the old reading when the
evidence is ambiguous or the grammar observation budget runs out.
For this kind of addition, an answer about varying arguments cannot
also turn the fixed name of the operation into a variable.

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from substrate.world_adapter import WorldAdapter

def sample(name, args="path, limit(a)", op="send", local="mode"):
    return f"def present({local}):\n    {name}, size = {op}({args})\n    return {name}\n"

before = {n + ".py": sample(n) for n in ("east", "west")}
after = {k: v.replace("limit(a))", "limit(a), mode=mode)") for k, v in before.items()}
with TemporaryDirectory() as folder:
    saved = Path(folder) / "lesson"
    with closing(WorldAdapter(seeds=())) as w:
        lesson = w.preview_working_files(after, parents=before, unit="auto")
        args = dict(lesson_ids=lesson["lesson_ids"])
        files = {"use.py": sample("reply", "src, scale(h)"),
                 "skip.py": sample("other", "src, scale(h)", op="receive")}
        first = w.preview_working_files(files, **args)
        question, = first["questions"]
        assert not first["patch"] and question["path"] == "use.py"
        print(question["options"])
        answer = w.answer_working_files(files, first["request_id"], "carry")
        assert answer["changed"] == ["use.py:2"]
        w.save(saved)
    with closing(WorldAdapter.load(saved)) as w:
        files = {"new.py": sample("job", "file, bound(n)"),
                 "missing.py": sample("bad", "file, bound(n)", local="fallback")}
        reply = w.preview_working_files(files, **args)
        assert reply["changed"] == ["new.py:2"]
        assert reply["questions"][0]["exception"] == "reserved"
        print(reply["patch"])
```

The question offers the current arguments (`carry`), the ones from
the demonstrations (`fixed`) or the unedited call (`keep`). Review what
the answer covers before giving it. After a restart the graph retains
`file, bound(n)` and adds `mode=mode`. The second function lacks the
parameter, so the graph withholds its change.

In the [Python reader](../domains/code_practice.py), a keyword label
and the final attribute in `obj.name` do not count as local reads.
The graph compares the recorded names with those bound in the new
scope. It can also withhold `fixed` if a name would be unavailable
at any covered site. This is a check on observed bindings. Two
free names can have different global meanings. Neither a parse nor
the [scope checks](../tests/test_practice_argument_roles_migrated.py)
establish that a call will succeed.

On the inspected Ozagia page, the automatic reading now asked
about one site. Answering `carry` reproduced the complete changed
file. That answer is additional teaching. The [directory study](ocelot-directory-history.md#what-one-answer-buys)
separately measures what happens when a teacher always gives this
answer once, even if it would be a mistake.
