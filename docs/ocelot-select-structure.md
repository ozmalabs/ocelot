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
