# Can a developer leave the positions out of the whole change?

30 December 2026. Start at `a0a6951f` with the graph unchanged.

[Two of ten positions](ocelot-select-by-checks.md#result) could
be replaced by measurements of drag state. Test the remaining
eight. In a separate probe the graph already placed the new
object property, the alias and the removal of a redundant check
without any addresses. An example that attached the callback to
`canvas.onpointercancel` narrowed 21 possible parameter edits to
one. This explicitly names the property we want to change.
Restricting optional chaining examples to `drag` still left five
eligible sites. The rest of the implementation may work without
either cleanup.

## Plan

```mermaid
flowchart TD
 A[Teach six changes from two examples each] --> B[Reload and supply the parent file]
 B --> C[Remember the pointer in the drag record]
 C --> D[Check owner and unrelated movement]
 D --> E[Accept the cancel event and listen for capture loss]
 E --> F[Check a second pointer press]
 F --> G[Check release, cancellation and capture loss]
 G --> H[Compare bytes with the known implementation]
 G --> I[Run browser and unit tests separately]
 G --> J[Remove each change and repeat the event checks]
```

The teacher chooses the demonstrations, their order, the points
at which to measure behaviour and the checks. For three steps
use direct previews. For movement, a second press and the two
guards, supply the outcomes of progressively larger event suites.
The same graph chooses from the entire file at every step.
No supplied coordinates, edited snippets of the target file,
automatic formatting or access to the known result during selection.

Use the stored drag identifier and the observed calls to
`editedView` to check movement. Exercise release, loss and
cancellation with and without a drag. Keep the browser and unit
checks separate. Compare to the original parent and to the
earlier exact reproduction. Report retained checks, optional
accesses and any other differences even if all tests pass.

This is an inspected task. Count lesson and test information
as supervision. Keep controls on edited versions separate from
evidence for an independent repair.

## Result

**Seven changes with no supplied positions restored all 15
measured behaviours.** The [independent browser and unit
runs](../evaluation/reports/ocelot_native_20261229/studio-sequence.json)
also passed. The [replay](../evaluation/repository_coding/studio_sequence.py)
used six named lessons, twelve demonstrations, a human order
and three increasing sets of tests. The demonstrations specify
substantial parts of the implementation, including both guards
and the exact canvas property for the parameter change.

| Step | Input to the graph after teaching | Chosen locations in that version |
| --- | --- | --- |
| Store the pointer ID | Lesson | 901 |
| Restrict movement | 5 checks and seven single changes | 908 |
| Receive the cancel event | Lesson on the assignment | 921 |
| Handle loss of capture | Lesson | 921 |
| Ignore a second press | 6 checks and seven single changes | 900 |
| Restrict release and cancellation | 15 checks, five single changes and ten pairs | 922 and 933 |

The teacher answered no questions. One unrelated assignment
question remained open during the fourth preview. The three
suites cost 32 runs including their originals. The original file
failed eight of the final 15 checks. In separate controls, removing
any one of the seven changes reintroduced at least one failure.
The first control for the stored ID matched two canvases. Restricting
that control to the main drag record fixed the measurement without
changing the generated file.

Five browser checks passed in standard and WebGL modes, as did
the added second press check. There were 141 unit passes and five
skips. A new replay reproduced every selection and observation.
The file **differs on three lines**. It keeps `drag?.fields`,
`drag?.pin` and `drag &&`. The tests did not require removing
these checks. They do not prove equivalence for all executions.

Run in the [same trusted Studio environment](ocelot-select-by-checks.md#replay).

```bash
python -m evaluation.repository_coding.studio_sequence \
    ../ozmastudio "$work/sequence.json" --browser
```

A stronger test would keep one suite fixed from start to finish.
The agent would need to retain useful partial changes while
withholding the whole proposal if a failure remained.

[The fixed-suite run](ocelot-checked-sequences.md#results)
tested this next, including the split lesson and wrong order.
