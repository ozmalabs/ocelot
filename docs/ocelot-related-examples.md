# Can Ocelot find related examples in a mixed lesson?

29 December 2026. Start with `e3916f86`.
[Marking related edits](ocelot-record-transfers.md#results-of-grouping-the-last-two-examples)
helped in two revisions. [Blue-Pencil](https://www.microsoft.com/en-us/research/publication/on-the-fly-synthesis-of-edit-suggestions/)
identifies repeated edits during an editing session.
[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
learns a transformation from related examples. The question here is
whether Ocelot can recognise useful evidence in a collection of
demonstrations after a single transformation failed.

## Plan

```mermaid
flowchart TD
    A[Keep all demonstrations] --> B[Try the ordinary lesson]
    B -->|Consistent| C[Use the existing preview]
    B -->|Conflicting answers or explicit exceptions| D[Withhold]
    B -->|Unexplained change| E[Group the demonstrated replacements]
    E --> F[Look for one repeat with distinguishing input fields]
    F -->|Ambiguous| D
    F -->|One supported group| G[Replay using that group]
    G --> H[Check the distinguishing fields on new cases]
    H --> I[Report the scope of any preview]
```

* First try to explain everything. Never ignore a contradiction, a
  protected example or a question about a supported rule. Restrict the
  second attempt to an explicitly named kind of record.
* Group changes by the exact typed fields they removed and added. Use
  only a group with two distinct inputs that share a prefix distinguishing
  them from **every** other demonstration. Reject ties. Check that prefix
  on each new case. Keep all examples in the evidence for this decision.
  A later correction can invalidate the grouping.
* Require independence from example order. Test lack of a distinguishing
  prefix, a counterexample, a second supported group, persistence, changed
  evidence and suppression of an essential operation. Test a body outside
  programming first.
* Replay the [three-demonstration comparison](ocelot-record-transfers.md#how-much-does-identifying-related-examples-help)
  on all 37 files, with and without marking the last two examples. Report
  wrong predictions and changes to controls. Compare with the published
  numbers before inspecting responses. All of these are development data.
* For a separate check, fix the rules before generating a new composite
  task from the pinned tips. Mix edits of different kinds in different
  orders. Compare with the full lesson before this change and a teacher
  explicitly selecting the related pair. Evaluate all three on the same
  files. Separate this constructed exercise from recorded changes.

## Development replay

The graph at `8a639f3c` uses the same three demonstrated edits and
reports the sites in its chosen group and those outside it. Removing,
changing or adding evidence can change the selection. The first
attempt must have left an output unexplained or had inconsistent
layouts. A missing rule, a contradictory demonstration and an objection
to a supported rule cannot trigger a second attempt.

| View and instruction | Complete | Partial | Withheld | Correct sites |
| --- | ---: | ---: | ---: | ---: |
| Syntax, [earlier full lesson](../evaluation/reports/ocelot_native_20261229/scoped-third.json) | 3 | 1 | 12 | 5/68 |
| Syntax, [automatic grouping](../evaluation/reports/ocelot_native_20261229/scoped-third-grouped.json) | 4 | 2 | 10 | 11/68 |
| Syntax, teacher marks last two | 4 | 2 | 10 | 11/68 |
| Terminals, earlier full lesson | 2 | 1 | 13 | 4/68 |
| Terminals, automatic grouping | 4 | 2 | 10 | 10/68 |
| Terminals, teacher marks last two | 3 | 2 | 11 | 9/68 |

Each comparison had 16 unfinished revisions and 21 controls. No wrong
edits or changes on controls occurred. Reproduce with `--third` as in
the earlier comparison. The lessons and all three demonstrations
still come from the teacher.

## Constructed comparison before file selection

Use the current source trees at the [five pinned tips](ocelot-native-learning.md).
Skip the paths used in the [previous constructed exercise](ocelot-syntax-units.md).
Keep the same parser, outermost calls, safety filters and one path per
source digest. Inspect at most 1,000 further files per project. Pick
up to 12 with remaining work and 12 controls from each. Explain the
composition of any shortfalls.

* Choose a called name with two to 64 occurrences, all ordinary
  two-argument calls and at least two distinct spellings. Pick the first
  two distinct calls in source order to teach. Insert one unrelated
  demonstration by wrapping a different call in another call. Use
  digest order to select names and the unrelated site. Its source
  position can come before, between or after the two examples.
* Run two tasks on the same files. First rename the called function
  throughout. Next rename it and exchange its two arguments. Leave the
  rest byte-identical. The second task varies the literal replacement
  from one example to the next. Compare using all three examples with
  explicitly marking the related pair. The agent sees the parent, the
  working file and the view. Only the teacher and grader see the targets.
* Freeze every response before grading. Apply with Git and compare with
  the expected source, allowing exact subsets as partial. Report
  unintended changes including changes on controls. Change just the
  graph seed between the two automatic runs. Do not run project code.
  The produced call names are artificial and executable correctness
  is outside this test.

### First result

[The first submissions](../evaluation/reports/ocelot_native_20261229/grouping-first.json)
used the reader and harness at `14774af1`. The automatic runs differed
only in the graph at `e3916f86` and `8a639f3c`. All five repositories
provided 12 cases with remaining work and 12 controls. The unrelated
example came first in 42 files, between the examples in 14 and last in
64. Both tasks reuse all 120 paths. Other studies may have used the
same source trees.

| Task | Graph or instruction | Complete | Partial | Withheld | Correct sites |
| --- | --- | ---: | ---: | ---: | ---: |
| Rename | Earlier graph | 0 | 0 | 60 | 0/287 |
| Rename | Grouping | 44 | 9 | 7 | 229/287 |
| Rename | Explicit pair | 44 | 9 | 7 | 229/287 |
| Rename and swap | Earlier graph | 0 | 0 | 60 | 0/287 |
| Rename and swap | Grouping | 0 | 0 | 60 | 0/287 |
| Rename and swap | Explicit pair | 43 | 9 | 8 | 228/287 |

All 60 controls remained unchanged under all conditions. No wrong
edits occurred. Grouping found a pair for every simple rename and
none of the swaps. This measures recovery from a deliberately mixed
lesson with a specific extra change. It does not estimate the success
rate for a new repository request.

## A change that moves existing fields

The literal replacement is different when the values move. Compare
changes by the typed fields that disappear or appear, leaving the
existing solver to account for the order of surviving fields. Use this
only to **form** a hypothesis, and require positional separation and
exact replay again. Check ambiguity if two different partitions have
support. Verify that the graph refuses incompatible instructions,
including compatible sets of values in different arrangements. Retain
both the initial measurement and the replay.

For a transfer check after freezing the next graph, choose further
files with a different call arity. Put the unrelated edit at a second
function with the same arity and a different change. Include a
deliberate conflicting example on the target function as a separate
control. The inputs should give no preference to either interpretation.
Report an unwanted preview on those controls even if the output
matches one of the plausible transformations.

### Replay and transfer protocol

At `013ec2e3` the [replay](../evaluation/reports/ocelot_native_20261229/grouping-replay.json)
matched the marked pair's counts in both tasks. The rename result stayed
the same. The swap now completed 43 files with nine partials and eight
withheld, or 228 correct sites of 287. The new controls and the 37
earlier recorded revisions retained their outcomes. Grouping still
needs a shared input prefix and exactly one supported partition. Two
possible groupings, even one contained in another, block the second
attempt.

Freeze that graph. Exclude the 120 constructed paths above as well
as those excluded last time. Keep the same filters. Inspect up to
1,000 additional files per repository with a cap of 12 selections
each. Look for three to 64 outer calls to a single named function,
each with three ordinary arguments. Choose two different calls with
three distinct arguments each. Require a different function called
with three arguments in the same file.

* Show a rename and a left rotation in the first two selected calls,
  and a different rename without rotation at one unrelated call.
  The intended result continues the first rename and rotation.
* On the identical input, change the direction of rotation at the
  second teaching site. The two examples now require different
  arrangements. Count any further suggestion on this variant as
  unwanted.
* Compare `8a639f3c` with `013ec2e3` and the explicit pair on the same
  reader. Keep the held outputs in the grader. Count partial results,
  wrong changes and controls as above.

### First three-argument transfer

[The transfer check](../evaluation/reports/ocelot_native_20261229/grouping-rotation.json)
at `1d887052` found 51 eligible files, 12 per project except for
three in Studio. Studio ran out of paths after 86 further inspections.
None of the 51 paths occurred in either previous constructed set.

| Case | Graph or instruction | Complete | Partial | Withheld | Correct sites |
| --- | --- | ---: | ---: | ---: | ---: |
| Rotation | Literal grouping | 0 | 0 | 51 | 0/206 |
| Rotation | Grouping by missing and new fields | 28 | 9 | 14 | 138/206 |
| Rotation | Explicit pair | 28 | 9 | 14 | 138/206 |

**There were no wrong edits.** All 51 opposite-direction controls
were unchanged under all three conditions. The new graph recovered
the same patch bytes as the explicit pair in every case in both
variants. For the rotation it identified a group in 51 files, yet
could only continue 37 of them. The ability to recognise the pair and
the ability to carry out the remaining edits are different.

These are constructed changes on real files. They demonstrate transfer
to a new arity and new files. There is still no evidence that this
success rate carries over to the changes a maintainer would request.

### Reproduce the comparisons

Use the [environment for the history exercises](ocelot-native-learning.md).
In a **fresh disposable checkout** at `1d887052` put the five histories
in its parent directory or supply their location with `--siblings`
during selection. Keep `work` private. Only the seed file changes
between runs. Run each command in a new process.

```bash
work="$(mktemp -d)"
trial=evaluation.repository_coding.mixed_examples
python -m "$trial" select "$work/pairs"
python -m "$trial" select "$work/triples" --triples "$work/pairs"
git show e3916f86:seeds/binding_transfer.json > seeds/binding_transfer.json
python -m "$trial" before "$work/pairs"
git show 8a639f3c:seeds/binding_transfer.json > seeds/binding_transfer.json
python -m "$trial" after "$work/pairs"
python -m "$trial" marked "$work/pairs"
python -m "$trial" grade "$work/pairs"
python -m "$trial" before "$work/triples"
git restore --source=HEAD -- seeds/binding_transfer.json
python -m "$trial" after "$work/triples"
python -m "$trial" marked "$work/triples"
python -m "$trial" grade "$work/triples"
```

For the two-argument replay use a fresh copy of the selection and
its inputs, repeat `before` with the initial seed, and use the
`013ec2e3` seed for `after` and `marked`. The selection and grade
digests bind the evidence to the actual files.
