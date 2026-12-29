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
