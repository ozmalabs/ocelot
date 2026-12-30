# Can one instruction produce a checked change in four files?

30 December 2026. Starting point `64cfc9c1`.

The [first experiment](ocelot-sequences-across-files.md) needed
the instructor to divide six edits into two tasks. The graph
could check three changes together, in two different files.
It should have to discover which changes go together when we
offer all four files and the same requirements.

## What the first attempt showed

Giving two examples of each transformation with `--unit parameters`
and `--unit call` left the new keyword inside larger syntax fields.
Ocelot could not learn which part of those fields came from the
instruction. Asking the reader for the tokens with `parameters/*`
and `call/*` gave two supported lessons. In the call examples the
surrounding function name and return statement were identical.
No call was proposed inside the Ozagia assignments.

Varying the function names and putting one call in an assignment
gave exactly the intended two call alternatives per module.
We then showed two short checked changes on individual files and
named them with a phrase. After a restart, `require force for staleness`
expanded to `accept force` and `ask staleness for force`. Neither
`force` nor `staleness` had appeared in the demonstrations.
We chose these words after reading the target commit.

On each pair of files the graph made a three-site proposal in
ten measurements. With all four files, the graph withheld the
proposal after sixteen measurements. Four of the eight pairs
each cleared one different failed check. Each of the six sites
participated in at least one such pair. The checks for one group
of callers still failed when the other group worked.

## Research and plan

[ITER](https://arxiv.org/abs/2304.12015) studies how to improve
partly successful edits, including repairs in several locations.
[Work on validating partial patches](https://omarbat92.github.io/omar-website/Confpapers/ICSME_2025-2.pdf)
explains why faults may interact and why checking parts alone
can mislead. Use an improvement to suggest a combined version.
Test that version and every smaller subset directly.

```mermaid
flowchart TD
 A[Teach on short examples and save one phrase] --> B[Run the phrase on two pairs and on all four files]
 B --> C[Keep every single and paired result on the same initial snapshot]
 C --> D[For each original failure find its unique smallest measured repair]
 D -->|Missing or conflicting evidence| E[Withhold]
 D --> F[Unite the sites and exclude overlaps]
 F --> G[Count all remaining comparisons before running any]
 G -->|Over budget| E
 G --> H[Measure the full change and all untested subsets]
 H -->|Smaller solution or failed final check| E
 H --> I[Repeat the complete version and recheck the earlier evidence]
 I --> J[Grade with project tests, additional inputs and omitted requirements]
```

1. Freeze the four-file reproduction and teaching cost. Compare
   the phrase with the two explicit steps and an untaught request.
   Hold the tests, locations and demonstrations fixed. Supply
   each pair separately for comparison. Omit one requirement in
   turn and measure every result with the complete requirements.
2. Keep the existing joint and three-site procedures. If those
   find no candidate, ask whether each original failure has a
   unique inclusion-minimal repair among the single versions and
   cross-lesson pairs. Require no new failure in those witnesses.
   Require both lessons and disjoint source ranges. Withhold a
   change if any obligation has two unrelated explanations.
3. Bound the union at six sites. Seven sites would have 127 nonempty
   subsets, exceeding the budget for this experiment. Keep the
   limit of 100 combined versions total, including pairs already
   measured. Never test an arbitrary prefix. Require a repeat of
   the exact successful version.
4. Check several shapes and word orders, new regressions in the
   union, passing smaller combinations, alternative and missing
   explanations, stale measurements, missing rules and feedback
   after reload. Keep the source adapter limited to rendering
   and observing requests. Hold the same five-repository checks
   and comparison with the starting revision.
