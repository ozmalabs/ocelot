# Learning what change follows an edit

30 December 2026, Melbourne. Start at `9e797566`.

On [other branches of the five histories](ocelot-local-questions.md#result),
we found no new correct edits beyond the reviewer's answers.
Consider a new public argument. A second edit might pass it into
a helper. Duplicating the declaration would be wrong.

[A Structural Model for Contextual Code Changes](https://arxiv.org/abs/2005.13209)
represents the change itself when predicting a related edit.
Here the graph can already isolate what changed in one record
and learn a relation between two records. Can it learn a relation
**between two changes** using those same operations?

## Experiment

```mermaid
flowchart LR
 A[Mark two pairs of related changes] --> B[Isolate what was added at each site]
 B --> C[Learn how the second addition depends on the first]
 C --> D[Rebuild both changes in each pair]
 D --> E[Save and reload]
 E --> F[Supply a different first change]
 F --> G[Find compatible locations]
 G --> H[Choose where the second change belongs]
 H --> I[Check the patch and behaviour]
```

* Start with additions that preserve all existing fields. Keep their
  surrounding evidence. Require at least two distinct first changes,
  a variable that carries across and exact replay. A different
  spelling on the right can be learned from examples. Do not
  hardcode argument names, call syntax or a forwarding template.
* Test the graph on records outside programming first. Check
  unrelated records, repeated evidence, an unaccounted output,
  different teachers, a contradictory example, withdrawal, a
  target that already has the value and independence from a
  second agent. A selected address cannot make an unsupported
  prediction valid.
* Give a developer a way to name the pairs and the new first
  edit. Require an identified destination before releasing a
  patch. Use the same paths, source checks and Git previews as
  other working lessons. Treat target selection as instruction.
  Check after a restart with new names and other files.
* Revisit the parameter and forwarding examples identified after
  the comparison, including Ozma `bb566c62` and `411119bf`. Keep
  these in development. Count teaching pairs and destinations
  alongside results. On a separate small program test the default
  and explicit overrides and show that omitting the proposed edit
  breaks the behaviour.

## Guided result

The [first run](../evaluation/reports/ocelot_native_20261229/linked-first.json)
at `5cf4b3f5` matched four of six files. The two JavaScript lessons
failed to bind a value that moved between roles. A change can add
a name in an argument and use it as a property. The value is the
same even when the grammar assigns different roles.

At `54fa7816` the graph learns the output role separately. It
requires every example to agree on where the value came from.
If two origins are still possible, they must agree on the new
input too. After a linked edit the adapter parses the whole file
and compares the typed fields. A string containing `a + b` cannot
silently turn into three tokens in place of an identifier.

The [replay](../evaluation/reports/ocelot_native_20261229/linked-replay.json)
matched **six of six files**. All six were inspected in advance.
The developer supplied twelve pairs in six small teaching files
(1,977 bytes counting both versions), six actual first edits and
six destination choices. Each row used a separate session and an
explicit lesson ID. The graph included each destination in its
question. No patch was returned without a destination.

| Repository | Revision | First line | Choices | Selected line |
|---|---|---:|---:|---:|
| Ozma | `bb566c62` | 31 | 1 | 60 |
| Ozma | `411119bf` | 32 | 4 | 59 |
| Ozma | `642a3218` | 169 | 2 | 204 |
| Ozma | `b9e7c342` | 3 | 1 | 25 |
| Ozma | `978393b1` | 34 | 7 | 70 |
| Ozagia | `f6ba5bee` | 39 | 1 | 55 |

The [driver](../evaluation/repository_coding/linked_edits.py)
uses the [prepared branch files](ocelot-local-questions.md#result).
Run `python -m evaluation.repository_coding.linked_edits "$study/later" "$study/pairs.json"`
from the Ocelot root. This compares complete file bytes. It does
not run historical code. A separate [executable test](../tests/test_code_practice_migrated.py)
checks a new Python option. The override fails before the patch
and passes afterwards. The default and another caller stay unchanged.

## Find a lesson from the change

Can all six lessons coexist without the developer choosing an ID?
Replay them in a shared session in each teaching order. Give the
graph only the new first change, then the same destination as
before. Retain the exact-file check. Include a conflicting lesson,
a repeated lesson, a different syntax unit and a withdrawal on
smaller examples. Require agreement before exposing a patch.

## Shared result

At `cff52288` the agent picked the matching lesson in all six
[replays](../evaluation/reports/ocelot_native_20261229/linked-library.json)
without an ID. The two teaching orders produced identical reports,
including candidate counts and complete file hashes. Give the driver
`--library forward` and `--library reverse` with separate outputs.
The graph rechecks the set of matching lessons before releasing a
preview. Tests add a conflicting third lesson to two agreeing ones
and add a dissent while a request is paused. In each case it withholds
the disputed edit. See the [runnable example](ocelot-coding-ability.md#learn-a-follow-up-edit).

## Check how often those six lessons help elsewhere

1. Keep the same session and all six lessons. Give the graph only
   the first edited line of each file from [one example](ocelot-one-example.md)
   and [other branches](ocelot-local-questions.md#result). Exclude
   constructed examples and the six files used for development.
   Include all single-edit controls. Keep the earlier exercises
   separate from new changes.
2. At `da1aafca` Ozma gained seven commits since `25d5a2a2`. The
   same filters for 1 to 64 line replacements find two eligible
   paths in a single non-merge commit, one single edit and one
   with four. Include both. Before inspecting their remaining
   edits also freeze the ordinary one-example response.
3. Record which lessons match and where the graph asks about a
   second change. Before seeing the reference answer, ask for
   previews at the proposed locations. An independent comparison
   can then count how many destinations the developer could
   select correctly and how many suggested edits would be wrong.
   Score a question separately from an unsolicited patch. Count
   a refused file even if it never reaches the graph.

**No additional changes.** The [frozen responses](../evaluation/reports/ocelot_native_20261229/linked-other-first.json)
at `a3af5378` found a matching first edit on three controls and
zero compatible destinations. Two inputs were refused.
The [comparison](../evaluation/reports/ocelot_native_20261229/linked-other-grade.json)
shows 281 remaining lines across 126 files, with none predicted.
All 140 single-edit controls were left alone. No ordinary
one-example question was offered on the two latest paths.
The two files belong to `9480e11d` in Ozma. Other new work
includes new files and insertions beyond the exercise's scope.

To reproduce with the two preparation directories above, run the
following before reading any private responses. The grader regenerates
the two new inputs directly from Git.

```bash
python -m evaluation.repository_coding.linked_history "$study/one" "$study/later" "$study/links"
python -m evaluation.repository_coding.linked_history "$study/one" "$study/later" "$study/links" --grade
```

These results keep the six guided examples in perspective. The
agent needs evidence suited to the change. For example, adding
a value to a record gives it no example of writing a different
scoring expression in JavaScript.
