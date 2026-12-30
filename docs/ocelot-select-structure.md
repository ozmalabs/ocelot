# Learning how much of a record to open

30 December 2026. Freeze the graph at `4453f742` before the first
attempt. This is a development comparison on known files.

In [five guided changes](ocelot-choose-a-unit.md#results-with-the-extra-context),
the graph found complete groups after the instructor chose
`--within`. In the earlier [syntax comparison](ocelot-syntax-units.md)
a teacher could also select a view in which a whole expression
was one value. Opening its children would split that value. Never
opening anything would hide the fact that two arguments traded
places. Can the graph infer the useful view from two examples,
without a named syntax unit, an instruction or a supplied location?

## Design

* [NES](https://arxiv.org/abs/2508.02473) evaluates the location
  and the edit separately. Here we can count the proposals a
  reviewer would need to examine, and grade only actual changes
  against a held file.
* [Code Transformation Rule Synthesis](https://arxiv.org/abs/2609.03592)
  tests how much work a rule can do beyond its example. We have a
  native operation that recovers both a common shape and the values
  that filled its varying slots. We can test which fields a proposed
  view would allow the graph to transfer.
* [When Models Edit Too Much](https://arxiv.org/abs/2609.04061)
  measures unnecessary edits separately from correctness. This study
  counts any extra change as wrong, even if another proposal in the
  same file is correct. No sibling code is executed here.

```mermaid
flowchart LR
 A[Reuse the two frozen selections] --> B[Compare automatic views with a supplied view]
 B --> C[Record the first answers before grading]
 C --> D[Identify information lost at each boundary]
 D --> E[Require the same explanation across examples]
 E --> F[Withhold unresolved choices]
 F --> G[Repeat all files including controls]
 G --> H[Check transfer on a different operation]
```

1. Use the original [15 recorded](../evaluation/reports/ocelot_native_20261229/units-recorded-selection.json)
   and [120 constructed](../evaluation/reports/ocelot_native_20261229/units-constructed-selection.json)
   files. The two teaching edits are already visible in the working
   snapshot. Keep the 69 controls where this completed the task.
   Preserve the original pins and count refusals. Keep actual edits
   separate from the constructed argument swap and rename.
2. Use fresh sessions. Compare `--unit auto` with the earlier
   teacher-supplied view and with `--within` without a unit. For
   the latter, record the offered windows, reload the lesson and
   model approving **all** the offered addresses as a separate
   condition. Never consult the target to filter that list. No
   credit as a first proposal for a confirmed edit.
3. Seal all replies before reading the held edits. Apply each patch
   in a disposable directory, verify the bytes and use the original
   grader. Report exact files, exact subsets, wrong files, unchanged
   files, refusals, correct sites and changes to controls. Report
   every lost success. A located site alone earns no edit credit.
4. Use the result to guide a general change to graph rules. Keep
   the syntax reader independent of the desired edit and the
   generated seed free of language and project answers. Test
   records outside coding and include an incompatible alternative.
   Recheck the supplied view and the original automatic cases.

Run each file and condition in a new process with at most
60 seconds of CPU time. Count a killed worker as a refusal
and inspect it separately. That limit excludes time waiting
for other processes. Keep the reference edits in a different
directory during submission.

## First comparison

The [sealed answers](../evaluation/reports/ocelot_native_20261229/structure-first.json)
use `4453f742` with the driver at `622a7645`. A partial file has
only correct changes. Wrong files get no site credit. The separate
confirmation arm models a reviewer who accepts every offered window.

| Source | Input | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recorded | Supplied unit | 1 | 0 | 5 | 0 | 1/10 | 0/9 |
| Recorded | Automatic | 0 | 0 | 6 | 0 | 0/10 | 0/9 |
| Recorded | Confirm all | 0 | 0 | 6 | 0 | 0/10 | 0/9 |
| Constructed | Supplied unit | 38 | 14 | 8 | 0 | 249/331 | 0/60 |
| Constructed | Automatic | 0 | 0 | 60 | 0 | 0/331 | 0/60 |
| Constructed | Confirm all | 2 | 5 | 51 | 2 | 20/331 | 0/60 |

All 405 workers returned without a parser refusal or timeout.
The supplied unit lost two constructed completions since the
[earlier replay](../evaluation/reports/ocelot_native_20261229/units-constructed-replay.json).
On `a6717d0` and `d818275` the graph asked before removing a
locally bound name. This cost six correct sites under the mechanical
grader. Keep that safeguard.

The two wrong files came from the **31** approvals in the confirmation
arm. The graph learned a negated expression. On `3c51706` line 42
and `6d3f808` line 653 that expression appeared inside another call.
Both extra changes were plausible applications of the examples.
The constructed task covered outermost calls only. No such scope
was supplied to the confirmation arm. Keep both errors and inspect
the evidence for scope separately from the bindings in the edit.

## Which fields can explain both changes?

At `7d59b1b3`, the only changes to the learner are in the
[graph](../seeds/binding_transfer.json). The existing terms for
[aligning observations](../scripts/practice_units.py) first check
that all gaps, including file boundaries, agree exactly. Each
candidate needs two to 64 distinct changed positions. The
[reader](../domains/code_practice.py) shows the direct children
and all one-level expansions of those positions on both sides.
It reports which children are named. It has no rule for what a
call, a callee or an argument should become.

The [new terms](../scripts/practice_structure.py) require aligned
examples, one common layout per side, a stable named field on
the input and a route for every variable. Each such route has to
carry the same typed value in **every** demonstration. The
graph favours the most separately observed changes, then the
smallest total span, fewest fields and least opening. It only
collapses ties with the same evidence. The selected observation
still goes through ordinary learning, exception checks and a
fresh parse of any proposal. Selecting a view alone grants no
permission to write a file.

### Test another operation

Fix the rule at `7d59b1b3`. Give two examples in which a
three-element sequence becomes a four-element sequence. The
middle marker changes, two fields move and one is reused.
Try Python lists, JavaScript arrays and Rust arrays in separate
worlds. Save and reopen each lesson on a new file. Include
a nested value, a different marker, an already migrated record
and a different length. Check exact files and a second application.
Then contradict one of the output positions in the teaching set.
Require no automatic edit for that case.

These are generated expressions. The tests do not run them or
verify the effect of evaluating an expression twice. Never treat
a copied expression as evidence that repetition has no side effects.

All three [fresh tests](../tests/test_practice_structure_migrated.py)
passed on the first run at `2ec5859c`. The
[isolated runtime check](../evaluation/repository_coding/check_runtime.sh)
teaches a second version to an agent that already has a different
lesson. A fresh process restored it and proposed exactly one
additional change. A further process proposed none after the patch
was applied to the temporary copy. The coding profile now checks this
form of transfer and fails if either selection rule is removed.

## Repeat on the same files

The [second submission](../evaluation/reports/ocelot_native_20261229/structure-fields.json)
used `7d59b1b3`. We compared every response digest with the first
submission. All **270** responses for supplied views and the
confirmation arm were identical, including both wrong files.

| Automatic | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recorded | 0 | 0 | 6 | 0 | 0/10 | 0/9 |
| Constructed | 27 | 7 | 26 | 0 | 136/331 | 0/60 |

All 34 automatic patches matched the supplied view byte for byte.
The shortfall on the constructed task was **18 files** with competing
views. The supplied view would complete 11 and give exact subsets
on seven, worth 113 sites in all. For example, the two examples
may both be on the right of an assignment. That could be essential
or incidental. The examples alone do not tell us.

The one recorded success with a supplied view (`140841f`) edits
a nested call and its line wrapping together. In the automatic
comparison a varying receiver changed internally. None of the
observed views exposed a complete set of unchanged values that
explained the new fields. The historical result remains zero.
Every reported proposal awaits human review.

In the [next comparison](ocelot-scope-question.md) we answered
questions about ten actual addresses. The file contents and
demonstrations were unchanged.
