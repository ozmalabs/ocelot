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
