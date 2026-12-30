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

## One instruction after a restart

The [original graph](../evaluation/reports/ocelot_native_20261229/freshness-phrase-before.json)
and [new graph](../evaluation/reports/ocelot_native_20261229/freshness-phrase.json)
use the same [driver](../evaluation/repository_coding/freshness_instruction.py)
and [external checks](../evaluation/repository_coding/checked_freshness.py).
The teacher supplies four small before-and-after examples, then
two complete single-file rehearsals with one named check each.
The rehearsals cost twelve measurements in all. The stored phrase,
each explicit order and the untaught control start from separate
checkpoint loads. Each explicit order uses the four examples alone.

| Supplied files and instruction | Before | After | Measurements after |
| --- | --- | --- | ---: |
| Either pair, learned phrase | Exact | Exact | 10 per pair |
| All four, untaught phrase | No change | No change | 0 |
| All four, explicit steps in either order | No change | Exact | 66 per order |
| All four, learned phrase | No change | Exact | 66 |
| All four, one requirement missing, four trials | No change | One caller missed each time | 37 per trial |

The learned phrase produces the same bytes as all four files in
Ozagia `ba41b2fc`. On the parent revision, the two context checks
each need the signature on line 12 of the test double and one of
the calls on lines 112 and 218 of `proactive_context.py`. The two
lookup checks each need the other double on line 41 and one of
the calls on lines 47 and 109 of `structural.py`. The two original
behaviours must keep working. Use `--explain` to see the lines
that repaired each check, or `joint.reasons` in the JSON response.

There are 64 distinct versions including the parent. Each lesson
measures the parent and the final version gets another measurement.
Each measurement calls **two** external suites. The instructor
can save work by supplying the two pairs separately when the
division is already known. This experiment establishes no speedup.

The independent grading step uses six additional inputs and
seventeen tests from the project. The parent fails four of each.
All pass on the full result. The project tests run with the
remaining ten files of the commit supplied, including the actual
implementation of `force`. The two doubles and both modules were
chosen by hand. We inspected the intended changes and wrote
the teaching examples and the trusted tests. This is a guided
reproduction of part of one commit.

## When a test is missing

For each omission the new graph selects five of the six edits.
The missing change fails one withheld requirement and one extra
input. The project tests give 16, 17, 15 and 16 passes out of
17 for `context_first`, `context_second`, `lookup_first` and
`lookup_second` respectively. Even the version passing every
project test leaves one caller requesting the wrong behaviour.

## What the graph does

The [evidence terms](../scripts/practice_evidence.py) work on
sets of failed checks and the identities of changed sites.
[Joint edit rules](../scripts/practice_joint.py) keep the
two-site and shared-site procedures first. Only when those
comparisons give no candidate do the rules look for one
inclusion-minimal explanation per failure. For example, if a
single site repairs a check, a pair containing that site does
not explain it any better. An unrelated pair that also repairs
it makes the evidence ambiguous. Changes that break a previously
passing check cannot serve as explanations.

For the selected union, every smaller subset must have failed.
The final version has to pass twice. The graph rechecks paths,
source identities, test names, suite identity and earlier
observations on confirmation. The [adapter](../domains/practice_joint.py)
splices the requested original lines, presents complete files to
the checker and translates results. The existing substrate runs
the rules. There is no search for a test or a patch in the
adapter. More than six sites, overlapping ranges, an incomplete
comparison or more than 100 combinations stop this procedure.
Other repairs outside the measured set can still exist.

[Single-file tests](../tests/test_practice_joint_migrated.py)
and [multiple-file tests](../tests/test_practice_file_sequences_migrated.py)
cover rejected observations, reversed steps, alternative explanations,
equal file contents, changed results, limits and feedback after
reload. The [isolated CLI](../evaluation/repository_coding/check_runtime.sh)
uses the same phrase to repair different sums in two modules, leaves
a fifth assignment alone and checks the patch on separate copies.

To repeat the Ozagia exercise, use the
[evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with a trusted checkout.

```bash
work="$(mktemp -d)"
python -m evaluation.repository_coding.freshness_instruction ../ozagia "$work/freshness-phrase.json" --check
cmp "$work/freshness-phrase.json" evaluation/reports/ocelot_native_20261229/freshness-phrase.json
```

## Which line still needs a decision?

At `eb0e7c5f` all four incomplete requests had an incomplete
preview. A single taught edit can already indicate where
[the checks left a choice open](ocelot-select-by-checks.md).
Look for the same signal when two edits are working together.

[ClarifySDK](https://arxiv.org/abs/2612.04314) tests well-specified
and defective versions of programming requests. [Ask or Assume?](https://arxiv.org/abs/2603.26233)
studies how to identify requirements worth asking about.
[SWE-Together](https://arxiv.org/abs/2606.29957) evaluates an
interaction across multiple turns. A small experiment here can
compare the same source and words with a requirement present or
absent, then use a trusted check to answer a question. The
question itself should count as help needed.

1. Keep the saved lessons, test budgets, selected patches and
   measurements fixed. For each placement left out of a confirmed
   change, compare every measured group containing that placement
   with the same group minus the placement. Ask about that site
   only if every comparison preserves the set of failed checks.
2. Check all four omissions and all three complete requests.
   Hold a similar line constant with an explicit test, then remove
   only that test. Include an interaction visible in a pair and
   a change hidden by a test that combines requirements.
3. Show the exact original location and how many comparisons
   support the question. Reuse the ordinary instruction with an
   additional trusted test to settle the choice after a restart.
   Measure how often an answer leaves the original patch intact,
   how often it changes and what the additional run costs.

### What the questions caught

All four incomplete requests produced exactly one question, at
the missing call. Each had three comparisons. Changing that call
alone kept the parent's failed checks. Adding it to each of the
two possible signature changes kept the same failed checks as
the corresponding signature change alone. The complete request
and both explicit orders raised no question. Removing the
`unchanged_outcomes` fields from the
[report](../evaluation/reports/ocelot_native_20261229/freshness-phrase.json)
gives the same data as `eb0e7c5f`, including every measurement
digest. **All four incomplete patches were still incomplete.**

With `--explain` the CLI identifies the step and original line.
In JSON see `joint.unchanged_outcomes`. The graph compares by
file, step and site. It checks all measured neighbours, including
pairs and triples in which a difference can first become visible.
These results say the suite did not distinguish the change in those
comparisons. They cannot establish whether the line ran or what
the instructor wanted.

Use another `--test-edits` with a trusted test for the missing
behaviour and repeat the original request on unchanged files.
The [isolated command-line exercise](../evaluation/repository_coding/check_runtime.sh)
omits the second sum. Ocelot changes two assignments and asks about
two others. In a fresh process, the same saved phrase with the
second sum checked recovers all four edits. The fifth assignment
has its own check and attracts no question. The [file-set test](../tests/test_practice_file_sequences_migrated.py)
removes protection for an equivalent fifth assignment. The graph
asks about it. Restoring its protection leaves the same patch
and removes the question. Both runs take 21 measurements.

In Ozagia an instructor can supply the missing requirement by
restoring the corresponding test. A fresh run measures the complete
request again. That is 37 + 66 measurements or 206 suite calls
across the two attempts. The graph does not reuse a result for a
different suite. No developer answered these questions in a timed
study.

## A failure that needs two occurrences at once

30 December 2026. Start at `90f0a31e`. In the
[location replay](ocelot-substitution-history.md#when-one-answer-was-enough)
four requests with counts had no match. Two of them require
changing two occurrences of the same value to satisfy one count.
The existing graph tests one placement of each lesson together.
It can ask for a third placement when two of those pairs fix
different failures. Both pairs here leave the same count unmet.

[Research on repeated edits](https://arxiv.org/abs/2104.02386)
measures how often developers make similar changes in a single
patch. [Work on multi-location repair](https://arxiv.org/abs/2511.11012)
measures localisation and regressions separately. We can compare
failures when parts of the patch are removed, as in
[delta debugging](https://www.st.cs.uni-saarland.de/publications/files/zeller-tse-2002.pdf).
This experiment can check every proper subset of each proposed
triple. It cannot prove that the tests cover the task.

```mermaid
flowchart LR
 A[Compare singleton and pair results] --> B[Find an original failure that persists]
 B --> C[Find a partial repair with no regression]
 C --> D[Find two sites unchanged in isolation and beside that repair]
 D --> E[Run their pair without the repair]
 D --> F[Run the triple]
 E --> G[Reject if any smaller version passes]
 F --> G
 G --> H[Ask about ties or confirm the sole passing version]
 H --> I[Replay both orders and the saved phrase]
```

* Keep the existing measurement and review rules. Try the extra
  interaction only for a set of at most six eligible placements.
  Require a nonempty proper improvement by one placement. The
  other lesson must have two disjoint placements with no observed
  effect alone or beside that improvement. Count failures by name.
* Require failure of every smaller version and a clean repeat of
  the chosen result. Keep the same overall 100-combination limit.
  Check interactions with multiple answers, missing evidence,
  unrelated failures, new regressions, overlapping ranges,
  multi-file changes and review after restart.
* Repeat the 19 files with the same supplied instructions, tests
  and saved phrases. Compare extra measurements and all lost,
  gained or partial answers. Hold the other examples fixed.
  The partial answers on the short requests are a separate
  problem. A test that already passes cannot trigger this rule.

### What changed in the repeated-site trial

At `ecd7090b` the [graph](../scripts/practice_joint.py) uses
the original failures and the outcomes of every single and
cross-step pair. If a failure persists throughout, a placement
that repaired another failure can justify comparing two further
sites. For each of those sites the failed names must be identical
to the original when tested alone, and identical to the partial
repair when tested alongside it. Their ranges must be disjoint.
The two together might matter. Their pair and their triple with
the partial repair are the two unobserved versions. A passing
pair without the first change rules out the triple.

In the [isolated example](../evaluation/repository_coding/check_runtime.sh)
the two occurrences of `46` must add to `144` after the edit. A
separate check requires replacing `52` with `79`. Changing only one
`46` to `72` cannot repair the sum. The saved phrase now recovers
all three edits. The same interaction worked across
[separate files with identical contents](../tests/test_practice_file_sequences_migrated.py).
In [the controls](../tests/test_practice_joint_migrated.py) a
new failure in the triple, an altered reason at confirmation or
an earlier failed review kept the patch from being offered.

Only two results changed in the
[19-file comparison](ocelot-substitution-history.md#when-one-answer-was-enough).
Both had additional occurrence counts and previously yielded no match.

| Revision | Before | After | Measurements | With one truthful answer |
| --- | --- | --- | --- | --- |
| Ozma `4f8662fd` | No match | All three changes | 7 → 10 | Already exact |
| Ozma `94d6ee0b` | No match | Two passing triples | 10 → 13 | `29:57` recovered all three, 14 more measurements |

The short requests gave byte-identical responses, including the
two incomplete edits when a location was supplied. With counts,
seven of 19 matched in 141 measurements. Five more matched with
one answer each and another 48 measurements. The other seven
were withheld. There were no changes to completed files. The
explicit steps and the single instruction agreed on every initial
result. This tests partly completed files and occurrence counts.
It does not measure whether Ocelot could infer a requirement from
the issue or choose its own tests.

Repeat the [selection and predictions](ocelot-substitution-history.md#what-better-source-observations-changed)
and [questions](ocelot-substitution-history.md#when-one-answer-was-enough)
at `ecd7090b` in a new experiment directory. Verify the two results
with `sha256sum "$experiment/partial/grade.json" "$questions/answers.json"`.

```text
05c08e7be764d551c6da6246afb70d35a5fa18b5da7ce70e328e552ed6e1090b  partial/grade.json
28d048f0f533e517b009a812bb8209414217fab0aab2ef1fd5b3280611b92129  questions/answers.json
```
