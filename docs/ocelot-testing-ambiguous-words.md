# How many test runs can we spend on an ambiguous instruction?

30 December 2026. Start with the [frozen field experiment](ocelot-field-transfer.md).
In both detected OzmaOS cases the original lesson found several
possible inputs. When given the incorrect field name the graph
restored the right line in 54 runs each. Under the first policy a
tie among input words meant no candidate could be tested.

## Separate teaching from search

Two double-quoted examples led to no word on Studio's single-quoted
source. On a small separate file changing just one example to single
quotes sufficed to learn both spellings. The graph already knows how
to copy unchanged material. Keep the check for consistent quoting.

1. Keep the first results. Repeat affected exercises with the same
   graph and change only one example's quotes.
2. Separately, give an explicit test budget and the original four
   examples. Keep the same modules, names, checks and faults. Do not
   provide any line numbers. If an experiment is repeated on an exposed
   task, report it as a follow-up.
3. Combine the two changes and check every file, including the
   undetected mistakes and the controls on the original versions.
   Apply each proposed patch to a disposable copy and check its bytes.
   Retain wrong answers and the full cost. Confirm that no observed
   improvement depends on a different test name or a changed test.

## Plan

```mermaid
flowchart LR
 A[Interpret both gaps] --> B[Observe the failures twice]
 B --> C[Find all input words consistent with the traces]
 C --> D{Explicit limit and several possible inputs}
 D -->|No| E[Keep the previous treatment of a tie]
 D -->|Yes| F[Cost the full comparison in both orders]
 F --> G{Fits the limit}
 G -->|No| H[Show the cost and request more guidance]
 G -->|Yes| I[Test every input and replacement]
 I --> J[Check all original failures against the selected sites]
 J --> K{Exactly one stable answer}
 K -->|Yes| L[Show the instruction, evidence and patch]
 K -->|No| H
```

Use the existing `--trial-budget` with `--infer-word` to authorize
the comparison. Include the original runs. An instruction with
`k` possible sites needs one baseline, up to `k` single edits and
up to `k(k−1)/2` pairs. For each replacement, both orders together
cost at most `2 + k + k²`. Add the two initial trace runs when
locating an input. A complete comparison can cost less when a
single change works. Never take a prefix of the alternatives just
to make the comparison fit.

Test the cost boundary, reverse word order, missing and stale
evidence, interruption, alternatives that work equally well, a
later result contradicting an earlier one and a change at an
unobserved site. Remove a necessary rule to check where the
decision is made.
