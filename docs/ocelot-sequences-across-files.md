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
