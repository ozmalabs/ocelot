# Can the graph recognise a changed field in another position?

29 December 2026. Starting point `b30541b6`.

The [one-example study](ocelot-one-example.md) found only three
historical files where a second example finished the remaining
work. A class declaration, type annotation and call can contain
the same name in different positions. In Ozma `21b83239` changing
the declaration gave the graph no question about the annotation.

[Feedback-driven synthesis](https://www.microsoft.com/en-us/research/publication/feedback-driven-semi-supervised-synthesis-of-program-transformations/)
uses positive and negative judgements about other inputs alongside
demonstrated transformations. A [2026 study of transformation rules](https://arxiv.org/abs/2609.03592)
reports different results for applicability and correctness. Here a
candidate is useful only if the reviewer can recognise it, the graph
can learn from the answer and the new relation works elsewhere.

## Plan

```mermaid
flowchart LR
  A[Compare the two records] --> B[Isolate one replaced field]
  B --> C[Find the same field in a different position]
  C --> D[Ask about one occurrence]
  D --> E[Learn from the answer]
  E --> F[Replay every example]
  F --> G[Check the other positions]
```

* Reuse the graph's comparison of common beginnings and ends. A
  unique field replaced by a fresh field of the same kind can also
  appear in a different record. If the existing questions cannot
  help, ask whether the same replacement applies. No patch on the
  strength of this match. Keep the other fields intact.
* Require an address, respect explicit scope and negative examples,
  and recheck the evidence before accepting a saved choice. Check
  records outside coding, a restart, repeated fields, lookalikes,
  opposite answers and an independent behavioural example. An
  exact token match alone cannot establish symbol identity.
* Repeat the [same experiment](ocelot-one-example.md#repeat) and
  isolate what changed. Count extra questions on controls as a cost.
  Keep the first results even if the new behaviour is too broad.
* After development, freeze the graph and a separate historical
  selection procedure. Compare against `b30541b6` with the same one
  example and at most one answer. Freeze both sets of questions
  before the teacher consults the reference. Report overlaps and
  refusals. Exclude both instructed sites from credit.

## Development result

The [initial prompts](../evaluation/reports/ocelot_native_20261229/local-first.json)
at `3159a728` made six extra offers on the historical files. Two
were accepted, three turned down and one left unanswered.
[Accepting those two](../evaluation/reports/ocelot_native_20261229/local-answers.json)
resolved 17 more occurrences of the Ozma type and two method calls
in Ozagia `07833689`. One of those calls was outside the estimated
coverage. It used the original offset. At `c7174a99` the question
lists both offsets, and the graph bounds the answer by that list.

A separate counterexample showed a local parameter being renamed
because it had the same spelling as an outside class. A caller using
a keyword argument could break. The compiler reports local symbols
in named Python functions and classes. The reader now exposes
those sets. The graph checks for loss or capture of an occupied
value in an equal-width replacement. Names compare as sets across
restarts. An intermediate version using their JSON order rejected
37 valid answers after restart.

The [replay](../evaluation/reports/ocelot_native_20261229/local-guarded.json)
at `533fbce6` finished five files out of 103 with work left after
review. It got 45 of 237 remaining lines right. It made no wrong
changes and asked seven questions on the 75 controls. Repeating
both demonstrated lines literally got 12 right and 15 wrong, with
four extra changes on controls. Three constructed swaps renamed
locally bound helpers and now get no offer. That reduced additional
correct sites from 312 of 335 to 306 of 338. The constructed tasks
do not require that those new helpers exist.

The same [test](../tests/test_code_practice_migrated.py) exercises
the generated Python with a keyword call and checks that a different
function binding the intended new name gets no edit after reload.
This is a conservative local check. It does not follow imports or
resolve attributes and it cannot see inside opaque arguments.
Anonymous functions, comprehensions, decorators, private names and
nested classes need care. There is no symbol table check for the
other languages. Inspect the sites and use `--target-site` to narrow
a question.

## Separate historical comparison

Freeze `b30541b6` and `533fbce6` for the one-example task before
looking at the results. The previous filter already covered the
first-parent history of each project. Use non-merge commits reachable
through other parents of the same tips. There are 1,917 across the
five projects before exclusions. Exclude the eight matching revision
IDs already referenced by either line of work. Use the existing
line filter including adjacent edits, in the same order, with one
eligible path per commit and 1 to 64 replacements. Exclude exact
repeats of the parent file, target file or first edit in the 185
historical development cases or earlier in this selection. Record
repeated paths without using path names as a filter.

Use a fresh agent each time. Keep the questions and digests for
both versions before grading. Allow at most one choice per file.
Count a withheld change as no credit. Report separate controls and
the edits left after review. Compare with literal repetition both
before and after the same review. This tests replay on other
revisions of familiar projects. Related histories can share code
even where the exact file and demonstration are different.
