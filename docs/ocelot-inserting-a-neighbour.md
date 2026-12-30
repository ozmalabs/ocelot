# Adding a check before a statement

31 December 2026. Start at `cb1f97f9`.
[Studio](ocelot-typed-source-edits.md#teaching-from-an-export)
`40e6a032` adds a validation and a comment before a conversion.
The original accepts a comparison that an overflowing number
turned into `null` during conversion. This is an inspected example.
The teacher will supply the exact validation and comment twice.
The task is to find the right operation in a much larger body
and keep its complete arguments. The graph must learn where
the addition goes. The compiler and project tests will check it.

## First attempt

In two short typed functions place both lines before
`const a=parseWorkspace(JSON.stringify(v));` and
`const b=parseWorkspace(JSON.stringify({items: v.rows, extra: []}));`
respectively. The target statement has 106 fields.

* Automatic teaching gave `need_unit`. Adding `--within` gave
  `need_grouped_record`.
* With `function_declaration.body/*` the graph learned a span
  starting at the opening brace. The full file stayed unchanged.
  Asking for a smaller match gave `need_grouped_record`.
* Teaching with that same unit and `--within` gave
  `need_complete_sequence`. The added comment occupies one token
  before the first group. Omitting the comment exposed the
  complete statement and gave `need_insertion_context`.

## Plan

```mermaid
flowchart TD
 A[One intact child with a variable inner group] --> B[Compare one addition before or after]
 B --> C[Require exact replay of all fields and groups]
 C --> D[Restart and try a larger collection of records]
 D --> E[Reject partial additions and ambiguous matches]
 E --> F[Try both directions on code and on other records]
 F --> G[Try the Studio file with just the new test]
 G --> H[Compile, check behavior and compare with history]
```

Reuse the [existing rule for two additions](ocelot-surrounding-edits.md).
Compare a single sibling placed on either side. When ordinary
alignment fails, check whether the old single child has the
same delimiters and survives in full. Require at least one
new complete group, no split groups, exact copies of everything
outside the change and a witness for the variable part. Check
that the graph preserves the larger child in its new surroundings
and refuses to apply the same addition twice.
