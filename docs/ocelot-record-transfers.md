# Can Ocelot continue a change within a mixed revision?

29 December 2026. Start at `c93f33fb`. The earlier
[syntax comparison](ocelot-syntax-units.md) found only six unfinished
recorded call migrations in 2,093 files. Any change outside calls
disqualified a whole file. In the last 2,000 first-parent commits at
the [five pinned tips](ocelot-native-learning.md) the same history
filters give 5,260 candidate paths before checking syntax.

## Plan before selecting the cases

```mermaid
flowchart LR
    A[Align a single kind of record] --> B[Freeze a split by revision]
    B --> C[Teach the first two replacements]
    C --> D[Compare a line view and a syntax view]
    D --> E[Inspect development errors]
    E --> F[Test the change outside programming]
    F --> G[Freeze the new graph]
    G --> H[Compare both versions on the reserved set]
```

* Use the same Git inventory and exclusions as the recorded syntax
  comparison. Try outer calls and literal records. In Python use
  `call/argument_list` and `dictionary/pair`, in JavaScript
  `call_expression/arguments` and `object/pair`, and in Rust
  `call_expression/arguments` and `struct_expression/field_initializer_list`.
* Require the same number of outer occurrences and the same immediate
  parent kinds in both versions. Pair them in source order. Take two
  to 64 replacements. Keep only cases with another change **outside**
  the selected units. An ordinal match may include a move or a different
  use. This is a positional editing exercise.
* Use the parent with just the first two replacements as the input.
  The expected output is the parent with all replacements of this kind.
  Both must parse. Exclude repeated pairs of parent and expected file,
  and keep at most one path and view per revision. Use the original
  digest order for files and digest order for views. Cap each project
  at 40 with further replacements and 40 controls.
* Keep previously referenced revisions in development. Otherwise reserve
  commits whose digest begins with `0` through `5`. This reserves
  about three eighths without a target count per group. Related files
  and topics may recur. No claim of unseen projects or authors.
* Keep both sets private. Before reviewing any development errors,
  save the line and syntax responses using the [existing harness](../evaluation/repository_coding/syntax_units.py).
  Apply patches with Git. An exact subset is partial. Any unwanted
  change is wrong. A control needs no further edit. No sibling source
  runs. Publish counts and digests. Keep the review set closed until
  after freezing the new rules. A complete case still leaves the
  unrelated work in the revision undone.
