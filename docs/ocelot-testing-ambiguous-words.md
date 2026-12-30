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

## Four runs on the same 18 mistakes

Each row includes every mistake, even when none of the tests detected
it. The first run and its repeat produced identical JSON for all five
projects. All other rows are follow-ups on these same examples.

| Demonstrations | Allow a complete comparison of competing inputs | Exact, two gaps | Runs | Exact, given the incorrect word | Runs | Extra runs on 13 originals |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Both examples double-quoted](../evaluation/reports/ocelot_native_20261229/field-transfer/first) | No | 0 | 22 | 3 | 176 | 16 |
| [Vary quotes](../evaluation/reports/ocelot_native_20261229/field-transfer/contrast) | No | 0 | 32 | 3 | 204 | 22 |
| [Both examples double-quoted](../evaluation/reports/ocelot_native_20261229/field-transfer/budget) | Yes | 3 | 416 | 3 | 176 | 16 |
| [Vary quotes](../evaluation/reports/ocelot_native_20261229/field-transfer/both) | Yes | 3 | 534 | 3 | 204 | 22 |

Every patch in these four runs restored the original bytes. No
control produced a patch. Some controls stopped before testing. A
zero test count gives no evidence that a file is correct.

The three repairs were the same in all the successful conditions.
With both gaps, OzmaOS needed 110 and 134 suite runs and the SDK
needed 152 for those repairs. When the incorrect word is known,
give it. The comparison can be expensive and a larger budget alone
did nothing for the three Studio failures.

## Why a quotation mark and an assignment matter

The Studio lessons could use either kind of quote after seeing one
example of each. But changing a quoted key named `seconds` still
raised the same concern as changing a reference to a parameter named
`seconds`. The binding rules now use the existing string boundaries
when checking for a conflicting name. A real variable on the same
line still counts.

A [repeat on Studio and Ozma](../evaluation/reports/ocelot_native_20261229/field-transfer/quoted)
at `18016bbd` recovered two Studio files. Two different repairs passed
the third suite. The graph withheld that answer. The evaluator also
stopped a trial that would edit an assignment in Ozma. It permits
changes to reads only.

At `b1e64240` the Python reader exposes the compiler's `Load`,
`Store` and `Del` roles on attributes and subscripts. The graph can
retain a shared role by the same intersection it already uses for
enclosing syntax. Demonstrate two reads and it can distinguish
`a = obj.key` from `obj.key = a`. Demonstrate two writes and it
can make the opposite choice. Mix the two and it can lose that
distinction. This observation is syntactic. Python marks an
augmented assignment as `Store` even though it also reads the value.
Old lessons do not gain this evidence until shown again.

## Repeating all five projects with read and write roles

[All 18 results](../evaluation/reports/ocelot_native_20261229/field-transfer/scoped)
at `b1e64240` used the two quote styles and a limit of 256 suite
runs per request. **Six repairs matched the original bytes** in
each condition. Neither condition proposed a wrong patch.

| Project | Detected by tests | Exact in both conditions | Runs for two gaps | Runs with input supplied |
| --- | ---: | ---: | ---: | ---: |
| Ozma | 1 | 1 | 18 | 16 |
| OzmaOS | 2 | 2 | 246 | 114 |
| SDK | 3 | 1 | 154 | 36 |
| Studio | 3 | 2 | 178 | 58 |
| Ozagia | 1 | 0 | 6 | 16 |
| Total | 10 | 6 | 602 | 240 |

All thirteen controls remained unchanged in 22 runs. Eight mistakes
passed the supplied tests. Of the ten the tests detected, three had
too many possible words and one had two solutions. On Studio case
`0c14b2d3` the same key could change to `active` or `finished`
and still pass. More repeats of that suite would not distinguish
the two. Ask for the missing requirement.

The result depends on the teaching examples, syntax, trusted checks
and budget together. The [next comparison](ocelot-words-in-context.md)
asks whether the same roles that constrain a proposed edit can also
constrain where the missing words come from.
