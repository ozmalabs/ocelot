# Which condition produced these observations?

30 December 2026. Start at `3bd424d3`. The [predicate
learner](ocelot-guard-examples.md) takes a file position. If a
developer gives the current and intended results on the same
integer inputs, can the graph also find the site?

In a preliminary scan of five [repository snapshots](ocelot-call-history.md)
3,541 Python conditions fit the comparison grammar and naming
limits in files below 1 MiB. Of these, 1,378 shared their variable
names with another such condition in the file. This is a syntax
count. It includes untyped inputs and expressions that would not
be appropriate to change.

## Research and plan

[Nopol](https://arxiv.org/abs/1811.04211) uses passing and failing
tests and obtains expected branch values by intervention. Here the
teacher supplies the values. The agent never runs the source.
[Choose, Don't Label](https://arxiv.org/abs/2604.08792) uses
differences among candidate behaviours to elicit decisions.
We can show the remaining locations when several agree with
the observations. The [placebo comparison of fault
localisation](https://arxiv.org/abs/2609.00854) motivates separating
the value of localisation evidence from the advantage of restricting
the edit to a small region. Keep both simple baselines.

```mermaid
flowchart LR
 A[Read supported conditions and their inputs] --> B[Compare input names]
 C[Observe current results] --> D[Check every candidate in the graph]
 B --> D
 D --> E{One location fits}
 E -->|No| F[Show conflicts and withhold]
 E -->|Yes| G[Require both a failure and a preserved observation]
 H[Describe intended results] --> G
 G --> I[Learn the condition and ask about remaining disagreements]
 I --> J[Read the result back and check the file position]
 J --> K[Verify the patch on separate inputs]
```

1. Reuse the native expression reader, verifier, predicate search,
   questions and release check. The adapter exposes the observed
   expressions and renders the selected span. No positional guess
   or evaluation of the file in Python.
2. Require all named inputs, an exact file, a unique supported
   condition matching the observed outputs and evidence for the
   change. Keep observation and intent distinct across restart.
   Withhold on duplicates, missing evidence, contradictory
   behaviour or a competing site already matching the intended
   results. Support the original named return and manual location
   interfaces. Check scrambled observations and a removed rule.
3. Freeze the implementation and sampling before inspecting cases.
   Preserve the initial results. No benchmark number constitutes a
   reason to relax a check.

## Comparison before sampling

Use Git blobs at the pinned tips of Ozagia, Ozma, OzmaOS, Studio
and the SDK. Read ordinary UTF-8 Python source up to 256 KiB.
Consider complete conditions of the form `name op integer`, with
the literal on either side. Require at least one other supported
condition with the same set of names in this file. Use only the
six integer comparisons. Change a strict comparison to inclusive or
vice versa, or exchange equality and inequality. The teacher
identifies the input and literal. Give observed and desired results
at the boundary, one below and one above. No location, replacement,
recorded file or unchanged answer is given to the agent.

Select up to 12 distinct blobs per project in digest order and
one task per blob. Skip repeated blobs across projects. Save all
requests before grading. The baseline methods choose the first
eligible position with those names, or require unique names. Score
their location guesses independently from the solver. Compare
with giving the exact location to the predicate learner. Preserve
unanswered questions and multiple matches as separate outcomes.
Use an already corrected file and a duplicate of the observed
condition as controls.

Apply each patch independently and require the intended location,
unchanged surrounding bytes and the original truth table on held
integers. Execute only the isolated, restricted comparison over
integers. These are introduced errors at actual source locations.
The test assumes that inputs are integers, that the intended
condition uses the named inputs and that the developer can observe
its output. It cannot show that a fault in a running project can
be diagnosed from an issue or a failing test alone.

## First submissions

The [first comparison](../evaluation/reports/ocelot_native_20261229/conditions-first.json)
at `e2830f61` had **47 cases**. There were 12 each from Ozagia,
Ozma and the SDK, eight from OzmaOS and three from Studio. Every
case had competing names by design. We held out the original
source, the coordinates and extra test values. The instructor
supplied the path, parameter, integer literal and three pairs of
current and wanted decisions.

| Method | Located the intended condition | Correct patches | Other outcomes |
| --- | ---: | ---: | --- |
| First position with the name | 14 | Not tested | 33 wrong positions |
| Only occurrence of the name | 0 | Not tested | 47 withheld |
| Only match to the observed results | 46 | Not tested | One ambiguous |
| Graph given both sets of results | 7 | 7 | 40 withheld |
| Graph given the location and desired results | 47 supplied | 47 | None |

Six of the seven changed files matched byte for byte. One
differed within the expected condition and passed the independent
comparison checks. The directed run had 43 identical files and
four other correct conditions. The graph left 47 completed files
and 47 duplicate controls alone. Requiring only a unique observed
output vector would have selected a location on one completed
file. Adding the check for an existing intended result to that
simple filter leaves 25 locations and no selections on controls.
These baselines only select positions.

## Why 40 were withheld

In 33 cases the old and new results **always disagree**. Changing
`==` to `!=` makes it impossible to demonstrate one preserved
outcome. In seven more cases a different condition already
reproduced all the desired results. Insisting on one agreement
was intended to avoid localising from failing examples alone.
It also ruled out a complete specification of a reversal.

Test an alternative on this closed set. If the observations
show no agreement, require a pair of current and intended labels
for **every possible ordering and tie** of the names and literals.
Verify that the old condition mentions no other literal. Reuse
the graph's [ordering grid](ocelot-conditional-functions.md#a-cutoff-outside-the-default-probes).
Keep the checks for an existing result and a unique location.
Try missing ties, inconsistent labels, unseen literal boundaries,
negative values, reversed inputs and several parameters. Keep an
independent comparison with a different change and fresh files
apart from this development replay.

## Coverage replay

The [second submission](../evaluation/reports/ocelot_native_20261229/conditions-orders.json)
on the same files had **25 correct previews**. Of these, 22
matched exactly and three differed only within the condition.
There were no incorrect proposals or edits on the 94 controls.
One case had several matching sites. In 21 others a peer already
produced the intended results. The combined simple filter located
the same 25 sites. This comparison does not show an advantage
over a short script for position selection alone.

For each shared input, the graph ranks every argument and allowed
literal by counting smaller operands. The resulting list determines
all pairwise comparisons. For a complete reversal it requires
coverage of every such list on the ordering grid and checks for
unlisted literals in the old guard. A repeated ordering never
substitutes for a missing tie. The old and proposed expressions
must both belong to the comparison language. This check does
not generalise to arithmetic over the operands. Even complete
labels can leave no expressible answer.

## Fresh comparison plan

Keep the same pins. Exclude all 47 blobs in the first study.
Use the next up to 12 eligible files per project in the same
digest order. Instead of reversing or widening a comparison,
shift its integer boundary by one in a direction chosen from
the digest. Use the current boundary and both adjacent integers
as the set of allowable literals. Show the observed and desired
values at the current boundary and at offsets −2, −1, 1 and 2.
These inputs describe every ordering for the single name and
three consecutive literals. They can describe several different
ways to write the original comparison. Measure each first
submission before revealing the location or results on separate
inputs. Keep the controls. This selects new source blobs for
this exercise. Earlier work may have encountered the same code.

## Fresh results

The [first shifted-boundary run](../evaluation/reports/ocelot_native_20261229/conditions-shift.json)
at `eabd87e0` had **18 correct proposals in 35 files**. After
excluding the earlier blobs, we found 12 files each in Ozagia
and Ozma and 11 in the SDK. Studio and OzmaOS supplied no
further files. The 35 blob IDs are disjoint from the original
47. We have no measure of whether a developer would save time.

| Method | Correct location or patch | Incorrect location or patch | Withheld |
| --- | ---: | ---: | ---: |
| First matching name | 12 | 23 | 0 |
| Require unique names | 0 | 0 | 35 |
| Unique observed behaviour, location only | 32 | 0 | 3 |
| Also exclude an existing desired result, location only | 18 | 0 | 17 |
| Native agent, location and patch | 18 | 0 | 17 |
| Native agent given the exact location | 35 | 0 | 0 |

Of the 18 proposals, 15 restored the exact file. The other three
restored the expected behaviour on the test inputs and left the
surrounding bytes intact. The agent left all 70 controls unchanged.
The simple observed-result filter, without checking peers for
the intended result, would have suggested a position on two
completed files. In 14 damaged files a peer looked like the
intended answer. In three the evidence matched multiple sites.

This exercise gives Ocelot the meaning of a condition in a small
language. The test suite knows which inputs and boundary to
describe. It never asks the agent to discover the error on its own
or infer a whole program's behaviour from the condition.

## Repeat the comparisons

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Run the first comparison at `e2830f61`, then the covered replay and
new sample at `eabd87e0`. Use new output names for any later replay.

```bash
out="$(mktemp -d)"
conditions() { python -m evaluation.repository_coding.condition_sites "$@"; }
conditions "$out/guards" --prepare ..
conditions "$out/guards" --run initial
conditions "$out/guards" --grade initial
# Switch checkouts before replaying the first selection.
conditions "$out/guards" --run covered
conditions "$out/guards" --grade covered
conditions "$out/shifts" --shift ..
conditions "$out/shifts" --run initial
conditions "$out/shifts" --grade initial
```
