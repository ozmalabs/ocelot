# Does one lesson still work when the second change is in another file?

30 December 2026. Starting point `0c83564b`.

With one learned edit Ocelot can [compare placements across
files](ocelot-select-by-checks.md#one-lesson-across-files). With
two edits it can [coordinate changes on three lines](ocelot-combining-partial-edits.md).
The adapter accepts a sequence on only one file. If a change to
a caller needs a corresponding change in another file, checking
each file separately can give two inconclusive results.

## Why check the whole set?

[TRACE](https://arxiv.org/abs/2604.12220) studies when tools can
supply the next project edit and when a learned change is needed.
[CoEdPilot](https://arxiv.org/abs/2408.01733) distinguishes finding
places that need a change from generating the content of an edit.
Here the instructor supplies the files. Keep the existing learned
meanings and use the graph to decide which versions to compare.
A correct local replacement and a passing check on a file in
isolation cannot establish agreement between files.

## Choose an exercise

At the [five pinned revisions](ocelot-review-continuation-prompt.md#resume),
we applied the [worked example filters](../evaluation/repository_coding/transfer/worked_inputs.py)
over up to 2,000 first-parent commits per project. We allowed
previously seen commits and adjacent edits. Require at least two
files with one or two lines replaced, grouped by revision and by
extension for Python, JavaScript, MJS and shell. This gave 6 groups
in Ozagia, 3 in Ozma, 3 in the SDK, 11 in OzmaOS and none in Studio.

Ozagia commit `ba41b2fc` has two places to try the same task.
A production module calls `memory.staleness()` twice. The caller
should request fresh information with `force=True`. A test double
in another file has to accept the keyword. The same pair of changes
appears in a second module and a second double. These are four of
the fourteen changed files. We have seen the diff. Use both pairs
for supervised work and hold the other ten files outside the task.

## Plan

```mermaid
flowchart TD
 A[Teach both transformations and save] --> B[Record single edit and single file results]
 B --> C[Use one snapshot and one suite for both lessons]
 C --> D[Graph compares source and test identities on every run]
 D --> E[Ask for disjoint changes or another step on the revised snapshot]
 E --> F[Repeat the whole result before offering a patch]
 F --> G[Check exact files, fresh observations and project tests]
 F --> H[Challenge the result and repeat after restart]
 G --> I[Review coverage, omissions and cost]
 H --> I
```

1. Start with small examples and separate the question of learning
   a transformation from the question of coordinating its use. Keep
   the original results for comparison. Try both lesson orders.
   Record any additional guidance needed.
2. Use the existing graph rules for sequences, measured placements,
   joint changes and remembered instructions. Keep file identity on
   each placement. Require the same suite and all the same paths,
   including unchanged files. Check every source against the bytes
   the adapter rendered. A line number or identical text can occur
   in different files. Preserve existing single-file sessions.
3. Keep the tests independent of the proposed edits. A test double
   is source material here. It must never supply the names or
   results of the checks that select the edit. Grade the parent,
   partial changes and full changes separately. Report how many
   project tests actually distinguish the intended behaviour.
4. Test a learned request first demonstrated on one file, ordered
   changes, repeated placements, equal line numbers, duplicate
   file contents, unrelated files, missing tests, changed paths and
   confirmation, omitted graph rules and contrary review. Measure
   the exact patch and the cost of each proposal. Keep the engine
   and the standalone editor unchanged.

## What a single-file check misses

The [experiment](../evaluation/repository_coding/checked_freshness.py)
teaches two whole parameter lists and two method calls with
different receivers. After reload it supplies the two lesson IDs.
One check keeps the previous default. Two others call separate
production paths, recording whether a real test double accepted
the keyword. Missing that keyword or raising an exception in the
double fails the relevant check. No line numbers are provided.

In the context task both calls use a double for proactive context.
In the lookup task we connect the structural operations to the
other double for the experiment. The upstream tests use that
double for the prompt router, a different caller. This pairing
is part of the instruction. It was not inferred by Ocelot.

In the [first trials](../evaluation/reports/ocelot_native_20261229/freshness-before.json)
neither individual lesson found a solution in the two files.
Together the two lessons could only be requested on one file at a
time. Neither order worked on either file of either task.
The selection checks use only parent code for supporting modules.

The grading run supplies the rest of revision `ba41b2fc`, including
the actual memory implementation and the other completed file pair.
It checks 13 tests in the two files with doubles and the four new
intent tests. Three separate checks cover the default, repeated
requests in another state and ordinary calls.

| Files presented for grading | Context project checks | Lookup project checks | Separate checks per task |
| --- | ---: | ---: | ---: |
| Both from parent | 16/17 | 12/17 | 1/3 |
| Only the double changed | 16/17 | 14/17 | 2/3 |
| Only production calls changed | 8/17 | 15/17 | 1/3 |
| Both from commit | 17/17 | 17/17 | 3/3 |
