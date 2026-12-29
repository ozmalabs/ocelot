# Can a repair preserve relationships across methods?

29 December 2026

The [previous trial](ocelot-library-transfer.md) found the right file
for 13 of 15 tasks and produced four proposals. Each failed a further
test. Two confused mapping keys with stored values. A third replaced a
query identity with a callback. The fourth fixed one behavior in a
multi-part request.

## Work order

```mermaid
flowchart TD
    A[Freeze independent packages and scoring] --> B[Screen parents and references in isolation]
    B --> C[Freeze answers from earlier editors]
    A --> D[Write controls for the four observed failures]
    D --> E[Check operand replacements against existing writes and uses]
    D --> F[Trace options used in callbacks to the data that distinguishes them]
    D --> G[Recover missing reads or writes from the mapping protocol]
    E --> H[Rebuild edits from the parent and test refusals]
    F --> H
    G --> H
    H --> I[Replay older tasks and count lost repairs]
    I --> J[Freeze the new editor on the unopened tasks]
    C --> K[Compare all three editors on every qualifying task]
    J --> K
    K --> L[Challenge different passing implementations]
```

[PropR](https://www.mpg.is/papers/gissurarson2022propr.pdf) studies
property-based repair in Haskell. Here a useful property is that changing
the new *value* should leave the selected *key* alone. Try equal and
different keys and values, null entries and values that cannot serve
as keys. Test equivalent operations as well as distinct ones.
[PRISM](https://prl.korea.ac.kr/papers/oopsla25prism.pdf) studies how
edits affect program behavior, including the cost of rejecting a correct
change. A [2026 comparison](https://arxiv.org/abs/2603.11262) found that
overfitting detectors can perform poorly on actual candidate distributions.
Keep the original candidates, measure what a stricter rule costs on
the same inputs, and report the result on previously unseen changes.
These studies motivated the checks. They do not validate this editor.

## Independent selection fixed before screening

Use the [existing eligibility and grading rules](ocelot-library-transfer.md#decisions-before-screening).
Use the same batch size, guest support and limits. Add one sampling
constraint because the previous sample contained eleven TinyDB tasks.
Take at most three accepted tasks per project within each size group.
Record entries skipped at that limit separately, before setup. Keep
groups shorter than ten and report the actual denominator. No
replacement projects. The new sample concentrates on collections,
iterators and caches. It cannot estimate general repository performance.

| Local name and source | Pinned tip |
| --- | --- |
| [cachetools](https://github.com/tkem/cachetools) | `e1d6511a04d61a819c61691965b5bbdc7511418c` |
| [bidict](https://github.com/jab/bidict) | `6e4b00f8457d0edee32d9520fe7ddf2fd3b9d31f` |
| [multidict](https://github.com/aio-libs/multidict) | `969ff2c6e799e4ee590911abed91b0a780889bbd` |
| [immutables](https://github.com/MagicStack/immutables) | `1317f9d607b2a540aca37716e902adba56925a99` |
| [munch](https://github.com/Infinidat/munch) | `d6a54cac0e0d913e27f7cf59064d0e4c13f82e27` |
| [box](https://github.com/cdgriffith/Box) | `ee7d668d0c0f3eae58b6d110e85c7d994ce0dd48` |
| [cachelib](https://github.com/pallets-eco/cachelib) | `1c4089c370cda818ac75d1d0e674b88e605b5200` |
| [cacheout](https://github.com/dgilland/cacheout) | `7fd610f5392ead7dd37167f481f6abe8dbb87367` |
| [addict](https://github.com/mewwts/addict) | `75284f9593dfb929cadd900aff9e35e7c7aec54b` |
| [ordered_set](https://github.com/rspeer/ordered-set) | `9dfc91c27c0c56df2536036bec4a5b3f717ef2ba` |
| [more_itertools](https://github.com/more-itertools/more-itertools) | `a49d0c5db3087f8788b0c0c9cf11769e1240850d` |
| [anytree](https://github.com/c0fec0de/anytree) | `2e0a1b956172654d75aff93277ce3d883355e0bf` |

Use `a58ee2b8` as the original editor and `90971e11` as the editor
before this work. Use one evaluator and identical pytest support for all
three. The primary condition is the public test subset in the ordinary
order. Compare tickets and condition observations separately. Do not
inspect individual examples, traces, proposals, grades or reference
changes until all three sets of submissions are frozen. The goal is
still five accepted repairs per ten with no previously passing checks
lost. Smaller samples give descriptive evidence only. Never promote
a later replay or an extra test to an initial score.

### Screening

Three single-line and nine broader tasks qualified. The per-project cap
skipped 38 entries. The remaining exclusions were 215 setup problems,
18 changes without an executable difference, three without a failure,
seven failed reference checks and five with too few controls.
Retain all twelve and the selection digest
`46062f8b8c6b2bdfa302ee205e89666575599853a298d30caefc42a31606ab97`.

## First proposals

All three inventories were sealed before inspecting individual outcomes.
The [first comparison](../evaluation/reports/ocelot_behaviour_20261228/collections-intermediate-grade.json)
used `90971e11` and the [second](../evaluation/reports/ocelot_behaviour_20261228/collections-latest-grade.json)
used `ba0eacf7`. Each used the same submissions from `a58ee2b8` as its
baseline and the evaluator at `a146e9ed`. With one failing test function
and two passing functions as evidence, the primary result was **one
accepted change in twelve tasks**. This falls short of the target.

| Editor | Single line | Broader | Trials | Previously passing checks lost |
| --- | ---: | ---: | ---: | ---: |
| Original | 0/3 | 0/9 | 617 | 0 |
| Before storage work | 0/3 | 0/9 | 617 | 0 |
| After storage work | 0/3 | 1/9 | 518 | 0 |

The suite contained 382 checks. The accepted patch renamed a cache
configuration method and updated the constructor. Its bytes matched the
published change. It fixed four checks and preserved 25 in its module.
The editor ranked the correct file first on eight tasks. It asked for
clarification on eleven, including three that ran out of trials. No
other patch was proposed. Condition observations produced the same
outcome in 521 trials. A ticket alone produced no proposals.

### Effect on earlier tasks

Before grading this group we compared earlier submissions to those
made with `ba0eacf7`. All 68 earlier results below kept the same proposal
hashes and outcomes in the public, condition and ticket-only runs.
These are **development replays**. The numbers below use public tests
in their ordinary order. A passing alternative differs from published
executable syntax and earns no credit in the accepted column.

| Replay | Checks | Accepted | Passing alternatives |
| --- | ---: | ---: | ---: |
| [Calibration](../evaluation/reports/ocelot_behaviour_20261228/cal-storage-grade.json) | 103 | 4/8 | 2 |
| [First transfer](../evaluation/reports/ocelot_behaviour_20261228/fresh-storage-grade.json) | 437 | 12/20 | 0 |
| [Larger modules](../evaluation/reports/ocelot_behaviour_20261228/large-storage-grade.json) | 8,709 | 13/20 | 2 |
| [Cross-package](../evaluation/reports/ocelot_behaviour_20261228/cross-storage-grade.json) | 1,345 | 12/20 | 2 |

The [fifteen tasks studied directly](ocelot-library-transfer.md)
changed from no accepted repairs to eight, with two passing alternatives.
Those gains did not carry over at the same rate.

## Work after opening the tasks

One rename was refused solely because a different module defined a
subclass. A missing status query could be related to conditions that
prevent three different mutations. A bulk write bypassed a public
method overridden in subclasses. An iterator called a missing predicate
only when the result was consumed. These offer useful tests of how
the agent connects the failure to other parts of the program.

Check the original proposal under a further change of settings and
an override. For new attempts, require structural evidence for each
relationship and explicit counterexamples where inference would be
wrong. Repeat the sealed inputs unchanged. Record all later gains,
losses, refusals and further probes as development results.

### Does reading the example file help?

The [paired development run](../evaluation/reports/ocelot_behaviour_20261228/collections-examples-before-grade.json)
used `6cd63b0c` and the same 12 tasks. Both runs executed the same reduced
tests. Each file contained one failing function and two passing functions
with other test bodies removed. The second run also supplied the
reduced source through the existing `--repair-records` option. The
grader checked the digest of that source separately from the test
execution digest.

Ordinary repair produced six matches and one passing alternative.
All 382 checks were used to grade the outputs across the tasks, with
no regression. Record repair declined all 12 requests before a trial.
That mode requires a supported record relationship. Giving it a new
test file also changes which operations it will consider. This
comparison by itself cannot isolate the benefit of seeing assertions.

Next compare ordinary repair with the same editor permitted to follow
test assertions **as additional evidence**. Keep record repair separate.
Bind each example to a measured check and a production declaration.
Require a counterexample for any rule which extrapolates from an
example. Do not copy literal answers from test source into a patch.
Keep refusals when an example is incomplete or two relationships
conflict. Check that the new path preserves previously justified edits
and report any different answers, additional cost and lost checks.

### Compare the same editor with and without assertions

The [ordinary run](../evaluation/reports/ocelot_behaviour_20261228/collections-relations-grade.json)
and [paired trial](../evaluation/reports/ocelot_behaviour_20261228/collections-assertions-grade.json)
used editor `39ab2ada`. All twelve tasks had been opened. The paired
trial ran the same reduced pytest files for both methods. It checked
their suite identities as well as the separate digest of the texts sent
to the editor. The grader ran the complete modules. All 382 checks
contribute to the score across tasks. A withheld proposal leaves the
parent unchanged.

| Evidence | Accepted | Other passing | Withheld | Lost checks | Trials |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ticket alone | 0 | 0 | 12 | 0 | 0 |
| Ordinary checks | 6 | 2 | 4 | 0 | 65 |
| Condition probes | 6 | 2 | 4 | 0 | 67 |
| Checks and assertion source | 6 | 5 | 1 | 0 | 22 |

Five proposals were identical to the published file. The sixth used
the same executable syntax. The remaining five passed the full suite
with different implementations. Only the first six earn credit under
the original rule. **Every ordinary proposal kept its patch digest**
in the paired run. The three new proposals were all alternatives.
The shorter search counts include the confirmation. Each accepted or
alternative proposal in assertion mode took two trials. The unanswered
question took none.

* **Ordinary repair.** The editor resolved a subclass in a different
  module, followed repeated guards on updates, identified a missing
  predicate default and observed dispatch through an override. It
  related a lock used by snapshots to writers, preserved the identity
  of children in a shallow copy and passed an instance through a
  decorator without changing what the default callback receives.
  The earlier accepted rename still passed.
* **Assertions.** Ocelot compared the effects of mutation through two
  copies, identified arithmetic on a newly allocated path and
  separated transient state from tuple contents during serialization.
  Each rule checks the source relationship, the diagnosis and a passing
  control. In the traced candidate the formerly failing test must
  enter the relevant method. Every cited assertion line must run.
  A fresh untraced confirmation is still required. Ordinary checks can
  run when no assertion rule applies.
* **Limits.** Line coverage establishes that execution reached a line.
  It cannot show which subexpressions ran or establish what the
  developer meant. For instance a receiver may also be reachable by
  an alias. The rules recognize selected forms of direct calls and
  imports. The independent score remains **one of twelve**.

### Further checks

The first patch passed [three more tests](../evaluation/reports/ocelot_behaviour_20261228/collections-extra.json).
We then wrote [27 tests](../evaluation/reports/ocelot_behaviour_20261228/collections-unassisted-extra.json)
across the twelve tasks. During setup we corrected a sharing example
whose list was copied on assignment and supplied positional pairs
separately in the constructor example. The parents passed 3 of 27 and
the published versions 27. The [ordinary proposals](../evaluation/reports/ocelot_behaviour_20261228/collections-relations-extra.json)
passed 19 of 19 applicable checks. The [assertion run](../evaluation/reports/ocelot_behaviour_20261228/collections-assertions-extra.json)
passed 25 of 25. Refusals have no candidate result. These checks were
written after inspection and cannot be used for an independent score.

The tuple case illustrates why two edits can be necessary. Removing
the stored hash value alone left a newly deserialized separator that
compared unequal. Replacing just the separator still left stale state.
Removing either part from the proposed change made the original
serialization test fail again. The [regression tests](../tests/test_repository_assertions.py)
repeat both withdrawals on another tuple class and check that custom
attributes survive across pickle protocols. The new separator uses a
private type that must remain importable for the lifetime of the
serialized data. Migration of previously saved keys was not tested.

### Which value wins?

The mapping constructor tests distinguished a dictionary, a scalar and
a short indexed value. They never supplied conflicting values under
the same key. Ocelot asked for a policy before offering an edit.
The [comparison](../evaluation/reports/ocelot_behaviour_20261228/collections-policy.json)
reopened the saved question twice, once for each answer. The parent
passed 31 of 35 tests. Both orders passed 35 of 35. Only applying
keywords last matched the published outcome on both additional tests.
That answer cost 85 bytes including the policy for falsy inputs and
positional pairs. The difference between the answers is one word.
There is no independent evidence here for choosing that word from
the original ticket.

[Try a full file](ocelot-coding-ability.md#follow-assertions-in-a-trusted-test)
or [reproduce the paired trial](../evaluation/repository_coding/behaviour/README.md#compare-which-test-information-the-editor-can-use).

### Replay on earlier work

We ran the same editor at `39ab2ada` on the earlier 83 tasks with
the original tickets, reduced suites and condition probes. Compared
with the previous storage repair runs, the statuses, accepted changes,
patch digests and full test outcomes stayed identical in all three
modes. The table counts checks in the complete modules for each task.
The last two columns describe the ordinary reduced-suite runs.

| Earlier sample | Tasks | Checks | Accepted | Other passing |
| --- | ---: | ---: | ---: | ---: |
| [Calibration](../evaluation/reports/ocelot_behaviour_20261228/cal-relations-grade.json) | 8 | 103 | 4 | 2 |
| [Second sample](../evaluation/reports/ocelot_behaviour_20261228/fresh-relations-grade.json) | 20 | 437 | 12 | 0 |
| [Larger suites](../evaluation/reports/ocelot_behaviour_20261228/large-relations-grade.json) | 20 | 8,709 | 13 | 2 |
| [Other projects](../evaluation/reports/ocelot_behaviour_20261228/cross-relations-grade.json) | 20 | 1,345 | 12 | 2 |
| [Further projects](../evaluation/reports/ocelot_behaviour_20261228/general-relations-grade.json) | 15 | 319 | 8 | 2 |

Only two calibration tasks received a patch from the ticket alone.
These replays check for interference after the newer changes.
All 83 tasks had been opened. This comparison did not send the text
of assertions to the editor.
