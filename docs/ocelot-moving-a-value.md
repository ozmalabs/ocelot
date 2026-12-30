# Ask whether a value should move

30 December 2026. Start at `03c05eb3`. The [earlier guided
edit](ocelot-repeated-groups.md) needed two hand-written examples
and two site selections. Can the graph use the two edits already
visible in the file? Both moved the same quoted directory inside
a call. That is consistent with a fixed directory, a variable
that should travel with each call, and a change specific to
those two locations.

[Directed questions about real inputs](https://www.microsoft.com/en-us/research/publication/user-interaction-models-for-disambiguation-in-programming-by-example/)
give the teacher a concrete decision when several rules fit.
[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
learns syntax transformations from examples. Here the teacher
will see the exact candidate move before choosing whether the
example applies.

## Plan

```mermaid
flowchart LR
 A[Freeze existing edits and project checks] --> B[Locate the smallest change on a repeated edge]
 B --> C[Check a whole value has just one origin and destination]
 C --> D[Rebuild each demonstration with all other fields preserved]
 D --> E[Offer the new location for review]
 E --> F[Ask about the first unfamiliar value]
 F --> G[Learn only from an explicit answer]
 G --> H[Retest after restart and withdrawal]
 H --> I[Repeat on independent records in both directions]
 H --> J[Compare earlier project exercises]
```

* Start from the same working snapshot as the earlier exercise.
  Use `--learn-edits --within`. Supply no syntax name, further
  demonstration, coordinate or expected answer. Reload the
  lesson before requesting candidates. Choose the first offered
  location. Selecting the location alone must give no patch.
* Compare `keep` and `use` on the same question in separate
  processes. Accept the latter for this exercise. Apply only
  that one preview to the temporary working file. Reload, then
  select all remaining offers. Require no more questions about
  the same value. Check for repeated suggestions. Compare to
  history only after the last response. Execute only known
  versions of the inspected module.
* Withhold changes through mismatched operators or groups, with
  duplicate sources, after a stale answer and after losing the
  necessary evidence. Check a different language and data
  outside code. Distinguish questions, teacher choices and
  actual edits from unassisted completion.

The [baseline](../evaluation/reports/ocelot_native_20261229/source-only-before.json)
selected `binary_operator.left/*`. It reported `need_grouped_record`
and offered no site. The original five tests passed. Only two of
six nested cases worked. Run the [exercise](../evaluation/repository_coding/repeated_groups.py)
with `--original-only --check` to compare.
