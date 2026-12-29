# Can the editor use an example from another function?

After two [development replays](ocelot-behavioural-repair.md#rehearsal-after-opening-pydash),
measure transfer to other packages. The target remains five first
proposals out of ten that match executable syntax and pass all checks,
with no lost passes. Report each group even if it falls short. This
target covers code and tests. Developer time is a different question
which needs human participants.

## Priorities for this trial

[PreciseCoder](https://arxiv.org/abs/2610.18755) points to a failure mode
of rewarding passing tests alone. The same change may have erased useful
behavior outside the failing input. The earlier PyDash comparison showed
a concrete example when a shared producer lost ordering and multiplicity.
Look for the smallest consumer with a demonstrated alternative. Keep the
original operation for the other callers. Test which parts of the edit
matter on distinct examples.

[APCA in the Loop](https://doi.org/10.4230/LIPIcs.ESEM.2026.77) evaluates
a second decision inside the search loop. It can lose useful patches or
increase search cost. Measure lost opportunities as well as the number
of prevented mistakes. Preserve the old result, measure trials and
rerun the earlier controls. Ocelot uses the local Rust graph and isolated
test observations without a trained classifier or language model.

## Work order

```mermaid
flowchart TD
  A[Pin rules and package versions] --> B[Prepare new changes out of view]
  A --> C[Review previously opened examples]
  C --> D[Link callers to existing argument and result relationships]
  D --> E[Recheck new edits and refusal cases]
  B --> F[Freeze baseline answers]
  E --> G[Freeze revised answers]
  B --> G
  F --> H[Run full modules and compare executable syntax]
  G --> H
  H --> I[Report misses, lost passes and passing alternatives]
```

## Sampling fixed before setup

| Repository | Git tip |
| --- | --- |
| [Packaging](https://github.com/pypa/packaging) | `914ad35fce39be11e4c997aea03cfb57537f60aa` |
| [Marshmallow](https://github.com/marshmallow-code/marshmallow) | `3af05df9846b2727047b40b90df4c7e4e0b01095` |
| [NetworkX](https://github.com/networkx/networkx) | `48267e703e31b320b032213ee0a3ccc893a6e2d0` |

Use the [original filters and order](ocelot-behavioural-repair.md#comparison-rules-fixed-before-opening-the-new-examples)
across all three histories. Take the first ten single-line and first ten
broader changes that qualify, keeping every setup exclusion in the counts.
No replacement projects. The standard-library guest carries pytest and
the same pinned `typing_extensions` test support used in the PyDash
trial. Keep whole functions together in batches of eight for the full
module. No project-specific helper, fixtures, network or external data.
A missing dependency or inconsistent parent disqualifies a setup.

Both editors see the commit text and package sources from the parent.
In the public condition they can observe one failing function and two
passing functions with all their parametrizations. The revised editor
also gets a separate run with observations of conditions. The editors
have 128 trials and 300 seconds per condition per task. Do not open the
individual cases, patches, scores or private tests until both sets of
answers are frozen. Inspect only setup counts, repository layout and
aggregate progress beforehand.

Compare `a58ee2b8` with the new revision after working on older examples.
Record the chosen revisions and binary digests. Only a first submission
matching the published executable syntax and passing every check gets
automatic credit. Report different passing answers separately. Any
post-trial changes belong to development.

## A measurement issue discovered during setup

The first selection digest is
`677addeb53594841d4d653e61c992eca25e186b544e8ba276ee759ce8e5f0cd3`.
Of 219 changes screened, 183 had setup problems. Ten qualified in
each group. No individual case or submission has been inspected.

On an **older PyDash development task**, the installed Python 3.14.10
interpreter omitted a final return from both line-event traces after
a loop exhausted normally. The same return appeared on a break. The
return event reported the correct instruction offset on both paths.

Keep the primary trial on the earlier observer and scripts from
`5f7e2e7a`, including grading. Compare the same two editors separately
on the **same selected cases** with added return observations. Seal
all four sets of answers before looking at any score or individual case.
Neither run replaces the other. Preserve the original selection and
grading rules even where a change is lost to a time limit.
