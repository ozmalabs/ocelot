# Can a failing test supply the other word?

30 December 2026. Start at `56dc0ede`. In [the last comparison](ocelot-completing-instructions.md#ozagia-comparison)
the instructor supplied `read task phase as ?` and the graph
found `id`. Withhold `phase` too. On the same Ozagia file the
ordinary request `read task ? as ?` finds no alternative. The
completion option rejects two missing words.

## What ran on the original failure

I recorded statement coverage for each test in an isolated
copy. Thirty tests passed. Six failed. The original two wrong
field reads are in different helpers.

| Line | Failures that reached it | Passes that reached it |
| --- | ---: | ---: |
| 450, choose the key for each list item | 6 | 0 |
| 454, choose the key for the lookup | 0 | 0 |
| 465 and 468, check the phase | 1 each | 0 each |

At least one failure reached uses of four other keys. Only `phase`
occurred in the same role across all the failures. Restricting
the edit to executed statements would miss the second helper.

[IssueExec](https://arxiv.org/abs/2607.17286) explores using tests
to connect issues with source locations. [Traceback to the
Future](https://arxiv.org/abs/2612.32895) studies the difference
between where a failure surfaces and where it began. Here an
observation can distinguish which input to test. It cannot
justify an edit on its own.

## Plan

```mermaid
flowchart LR
 A[Two missing words] --> B[Find the learned input and output roles]
 B --> C[Read matching source units]
 C --> D[Observe tests and source lines twice]
 D --> E{One input seen by every failing check}
 E -->|No| F[Withhold and ask for guidance]
 E -->|Yes| G[Try the other words on the original file]
 G --> H[Compare single edits and pairs]
 H --> I{A stable winner explains the observed failures}
 I -->|Yes| J[Show the full instruction and patch]
 I -->|No| F
```

* The graph must identify the role of each gap. Only consider
  words observed in that role, including the receiver constraint.
  Different sites can supply evidence for the same word. Keep
  both the unobserved companion and changes that need a pair
  eligible for comparison.
* Require a stable source, suite, names, outcomes, line observations
  and lesson. Require the final selection to touch evidence for
  each failure and preserve all passing tests. If there is no
  failing test, do not offer an edit.
* Test an irrelevant failing test, grey areas where two words
  have identical coverage, inconsistent traces, withdrawal,
  repeated uses, one unobserved partner, a reverse word order
  and the old single-gap path. Check a fresh CLI example with an
  ordinary Python test. Repeat the Ozagia measurement without
  giving either field name or any line number.

## Try two missing words

Run [the one-word example](ocelot-completing-instructions.md#try-a-missing-word)
through the end of its shell block. It teaches `route read to filter`
and `route store to report`. The working file contains `min`, `max`
and `sum`. Keep the saved lesson, original file and trusted tests.
In the same shell, leave the input blank too.

```bash
python -m scripts.ocelot_code --root "$repo" --file scores.py \
  --ask-edit 'route ? to ?' --infer-word --test-edits "$work/test_scores.py" \
  --load-session "$work/taught" --explain
git -C "$repo" diff --exit-code -- scores.py
```

The failing check for `score` reached the call to `min` on line 2.
The other check calls `profile`. The graph tests `max` and `sum` in
both orders. It suggests `route min to max` and leaves `profile`
untouched. The two original observations bring the total from eight
to ten suite runs. The [isolated example](../evaluation/repository_coding/check_runtime.sh)
also runs with both offline rule generators and the separate repository
editor hidden.

The [seed rules](../scripts/practice_completion.py) request the
observations and identify the roles, alternatives and required evidence.
The [adapter](../domains/practice_completion.py) supplies source
units and reports the requested measurements. The
[reverse-order exercise](../scripts/measure_ocelot_utilisation.py)
asks for the replacement first. Removing any one of the three rules
stops completion while an ordinary learned instruction still works.

## Ozagia result

The [comparison](../evaluation/repository_coding/record_functions.py)
with graph `21dc91b3` starts with an inspected module from `1b954697`. Two
expressions have been deliberately changed. The teacher shows how
to look up a different field on two unrelated objects. The student
restarts before each request.

| What the instructor supplied | Tests of the original | Total suite runs | Result |
| --- | ---: | ---: | --- |
| `read task phase as id` | 1 | 4 | Exact |
| `read task phase as ?` | 8 | 32 | Exact |
| `read task ? as ?` | 10 | 34 | Exact |
| Two gaps, already correct or only the two weak tests | 2 each | 2 each | No patch |

The last full comparison used the same four alternatives, thirteen
distinct file versions and thirty-two runs as the one-gap comparison.
It added two observations of the original. See `instruction.location`
in [the saved report](../evaluation/reports/ocelot_native_20261229/record-functions.json).
Two runs produced identical reports. Earlier results in the file were unchanged.

The three observed lines (450, 465 and 468) differed from the two
changed lines (450 and 454). The first evaluation mistakenly required
the evidence to include only line 450. It rejected the right patch.
We corrected that assertion to include both other observations. It
still requires exactly the two edits, the full original file and all
36 tests, followed by two extra checks for repeated IDs. The runner
allows only the inspected field changes in those two expressions.
This limits what the experiment can establish.

A test can visit an unrelated line on its way to a failure. These
[checks](../tests/test_practice_completion_migrated.py) distinguish
repeated observations from proof. They exercise a misleading passing
change elsewhere, tied input words, missing evidence, different
failures at different uses of one word, withdrawal and inconsistent
suites. The graph withholds a suggested edit if a failure cannot be
connected to a **selected** site. It can still miss a bug or pick a
wrong repair under weak tests. Review each patch.

The teacher still provides the file, the object name, trusted tests
and examples of the operation. The observed source must have at most
five distinct words in this role, including the input. These are
bounded supervised repairs. No fresh ticket was attempted here.

## A keep example that matters

An early success depended on an accidental restriction. A local
variable named `phase` caused the graph to leave two correct
`task["phase"]` references in assertions alone. After the
[quoted-key correction](ocelot-testing-ambiguous-words.md#why-a-quotation-mark-and-an-assignment-matter),
the same demonstrations offered four sites. The trusted runner
rejected a trial on an assertion before executing it.

The current replay uses one more instruction. Alongside
`sample = bag["original"]` changing to `sample = bag["wanted"]`,
keep `assert bag["original"]` unchanged. In the CLI this is
`--keep-line 2` when teaching the first example. The real assertions
compare values, so there is another level of syntax around the
field. The graph used to remember only the exact distance from the
field to each enclosing role. It now also remembers which roles
were present only in the protected example. A partial match
requires clarification and cannot authorize the edit. This works
for [other kinds of records](../tests/test_binding_transfer_migrated.py)
and changes as the instructor adds or withdraws evidence.

`instruction.scope` in [the report](../evaluation/reports/ocelot_native_20261229/record-functions.json)
shows the sites offered before and after that instruction. The
teacher supplied no target lines. The extra example removed 465 and
468 from consideration for editing. The traces still include them.
All other results, including the 34 runs, the patch and the tests,
matched the [earlier run at `1bcc96a1`](https://github.com/ozmalabs/ocelot/blob/1bcc96a187623ee050d17dd09f73845011f9a18b/evaluation/reports/ocelot_native_20261229/record-functions.json).
