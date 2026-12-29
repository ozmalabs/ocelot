# Using a confirmed calculation at a new site

30 December 2026. Start at `7104fd62`.

In the [SDK exercise](ocelot-in-context.md#sdk-results), one
answer about equality resolved an ambiguity. An independent
observation can then confirm the result. Why should an instructor
have to label another case at every new use?

[XRepoSkill](https://arxiv.org/abs/2609.36807) compares successful
and unsuccessful executions and checks whether a behaviour recurs
across repositories. [The procedural memory study](https://arxiv.org/abs/2606.23127)
distinguishes learning on one task from transfer to another.
Use these distinctions to test the [existing learned functions](ocelot-learned-functions.md).
Reusing a program with different data is a limited claim. A
teacher choosing its name and arguments already supplies much of
the solution.

## Baseline

Teach the three cases for `select` in the
[collection tests](../tests/test_practice_collections_migrated.py)
and confirm it on `(["r","s"], [2,1], 1) → ["s"]`. The graph
tests 14 candidates and reports `confirmed`. At another call the
adapter rejects zero examples. Repeating a label returns
`need_new_input`. Giving it one new labelled case produces a
preview and tests all 14 candidates again.

## Plan

```mermaid
flowchart TD
 A[Learn and confirm a function] --> B[Save the graph and restart]
 B --> C[Observe a new file and request the lesson]
 C --> D[Check current evidence, dependencies and input bindings]
 D --> E[Bind the confirmed expression to its new operands]
 E --> F[Run its saved examples again and reparse the new expression]
 F --> G[Compare the learned and emitted programs]
 G --> H[Recheck the evidence before preview]
 H --> I[Check changed inputs, lost confirmations and conflicting examples]
 H --> J[Measure fresh labels, candidate search and behaviour]
```

Keep the search and confirmation rules intact. Recall must still
work when the search rules are removed. Removing the recall rule
must prevent a proposal. Keep the previous confirmation current
and verify that recall cannot manufacture an example or promote a
draft. Compare the same confirmed behaviour across new argument
names. Include a task that requires the opposite boundary. Count
any unwanted change and record exactly what the instructor had to
supply.
