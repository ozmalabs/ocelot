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

## Independent results on 29 December

**One accepted change in twenty for each editor.** The original editor
`a58ee2b8` and revised `98ea9387` made the same five proposals with
public checks. They located the right file first for 15 requests and
proposed nothing on tickets alone. The five-in-ten target was missed.
The [PyDash development gains](ocelot-behavioural-repair.md#reasoning-about-iteration-and-mapping-keys)
did not transfer.

The sample contains 16 NetworkX and four Marshmallow changes with
1,345 checks across their test files. No Packaging change qualified
before the cutoffs. Of 219 screened changes, 183 had setup problems.
Eleven had no executable change, two had no failure and two had too
few controls. One failed the reference check. The selection favors
changes that can run without optional dependencies. Some tasks come
from different revisions of the same module.

| Public checks, either editor | Agreed and passed | Other passes | Failed proposals | Withheld | Lost checks | Reported trials |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single line | 1 | 2 | 1 | 6 | 9 | 617 |
| Broader | 0 | 0 | 1 | 9 | 0 | 693 |

The [primary run](../evaluation/reports/ocelot_behaviour_20261228/cross.json)
and [return-observation comparison](../evaluation/reports/ocelot_behaviour_20261228/cross-returns.json)
agree on the outcome of every public proposal. Enabling condition
observations produced the same proposals in 1,198 reported trials. One
additional run on modularity stopped before a result in each condition
comparison. A diagnostic replay reproduced the guest CPU limit after
four seconds. This run counts as an error. No task was replaced.

### Independent probes after opening

* **Chordality** was the one match. A subgraph call needed the new
  candidate clique instead of the previous one.
* **Sparse blocks** changed membership in an edge view in another
  file, making the equality test unreliable. It missed a second failure
  upstream. Neither the first edge of a graph nor string endpoints
  worked correctly in the [additional checks](../evaluation/reports/ocelot_behaviour_20261228/cross-extra.json).
* **Negative cycles** passed 58 checks by short-circuiting a weight
  callback. A callable showed that the last check of the loop cost was
  gone. The published fix passes the endpoints and edge data. Counting
  callback invocations distinguishes the two implementations. The API
  does not promise that count.
* **Lowest common ancestors** passed 25 checks. The candidate effectively
  restored tree edges by inverting part of a filter. The published fix
  queries the original graph directly. Both found a common ancestor when
  possible for every pair on 64 four-vertex graphs. Both also returned
  vertex 1 as the lowest ancestor of vertex 2 with itself on the edges
  `(-1, 2), (0, 1), (1, 2)`. Vertex 2 should be its own lowest ancestor.
* **Isomorphism** used a node count for an edge comparison, breaking nine
  previously passing checks. The change also failed a graph with two
  edge colors and one node color. The published fix changes how
  partitions are padded.

These probes were written after seeing the answers. They help diagnose
the search and leave the original scores intact.

## Two replays after inspection

The first [development run](../evaluation/reports/ocelot_behaviour_20261228/cross-development.json)
on `613d0b04` repaired eight examples with the same executable syntax.
It also introduced a new error. An attempt to rule out duplicate vertices
made the path predicate impossible to satisfy. Four passing checks were
lost. The [first controls](../evaluation/reports/ocelot_behaviour_20261228/cross-controls-first.json)
also caught the problem.

For the [next replay](../evaluation/reports/ocelot_behaviour_20261228/cross-final-grade.json),
`b57c0e0f` rejected a count of distinct inputs greater than the number
of inputs. It could lift the singleton membership check to each vertex
before adjacency lookup. This preserved the distinctness check and
passed the extra path cases. The published change separates the
checks differently.

| Run with public checks | Single line | Broader | Other passes | Failed proposals | Lost checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial blind trial | 1/10 | 0/10 | 2 | 2 | 9 |
| First development replay | 7/10 | 1/10 | 0 | 1 | 4 |
| Second development replay | 8/10 | 4/10 | 2 | 0 | 0 |

The second editor followed exception types and decorators back to their
declarations. It recovered the distinction between an integer position and
a vertex label from reciprocal maps. It reused an earlier normalization
when expanding a prefix and preserved the remaining spelling. For parallel
iterables it consumed one label per choice, padding missing labels while
preserving the original value conversion. The published implementation
materializes both inputs. The difference is visible if an iterator raises
after the last choice or a label is updated after creation. The ticket
did not require either behavior. The constructor also consumes iterators
to create display text, so the extra read check supplies the iterator
after construction.

Across 1,345 module checks, 104 were public. The second replay took 589
reported trials. Additional condition observations produced the same
patches in 612 trials. Tickets alone still produced none. The
[second controls](../evaluation/reports/ocelot_behaviour_20261228/cross-controls-second.json)
reported 19 passes in 20 checks of nine proposals. The lowest-ancestor
shortcut was withheld. Both the published modularity patch and the
matching proposal fail to group two disconnected weighted edges as two
pairs when the weight field is `cost`. The edge lookup now uses labels
but the earlier total still reads the literal `weight` field.

Repeating the earlier [Click](../evaluation/reports/ocelot_behaviour_20261228/cal-final-grade.json),
[Boltons](../evaluation/reports/ocelot_behaviour_20261228/fresh-final-grade.json) and
[PyDash](../evaluation/reports/ocelot_behaviour_20261228/large-final-grade.json) examples preserved
4/8, 12/20 and 13/20 accepted repairs respectively across 103, 437 and
8,709 module checks. There were two other passes on Click and two on
PyDash. No previously passing checks were lost on those replays.
The second editor had already been developed on these examples.
Use the [next independent trial](ocelot-library-transfer.md) to assess
transfer. [Reproduction instructions](../evaluation/repository_coding/behaviour/README.md)
identify the observer versions.


## What changes when failures run first?

Earlier calls can fill a shared cache before a failing check runs.
The editor can now repeat the parent with those failures first.
It uses one complete observation at a time. Each trial runs in a new
guest. See [how to run it](ocelot-coding-ability.md#check-a-warmed-cache).

Both comparisons below used the 20 **opened** tasks. Each editor
submitted an ordinary and a reordered run. Each ordinary run took
589 trials and matched 12 published fixes.

| Reordered run | Same failure on repeat | Tasks with more lines | Additional lines | Accepted | Other passes | Trials |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [First run](../evaluation/reports/ocelot_behaviour_20261228/cross-order-grade.json) at `90971e11` | 18/20 | 8 | 242 | 12 | 2 | 423 |
| [Stricter frame check](../evaluation/reports/ocelot_behaviour_20261228/cross-relocated-grade.json) at `5de52316` | 19/20 | 7 | 228 | 12 | 2 | 491 |

Both reordered runs reached 30 more lines on the Marshmallow URL
fragment example and recovered that repair. The first run lost the
NetworkX edge-connectivity repair. Pytest displayed different addresses
in descriptions of otherwise matching Python objects on two tasks.

The second editor compares the actual failures and the recorded
exception frames. It can recognize changes to object addresses in
pytest explanation lines while preserving which references denote the
same object. It recovered the edge-connectivity repair and withheld a
different NetworkX repair. For the custom weight example, six further
paired observations agreed on `KeyError: 'distance'` and the frames in
`steinertree.py`. Only the reordered runs had a recorded frame on line
789 of `decorators.py`. A different call path warrants inspection.

Neither comparison gained an accepted repair overall or lost passing
checks on submitted changes. Stopping early on a changed failure saves
trials and can discard a useful change. Trial counts alone therefore
say little about efficiency. On the [next 15 tasks](ocelot-library-transfer.md#blind-results)
this mode reached no additional lines.
