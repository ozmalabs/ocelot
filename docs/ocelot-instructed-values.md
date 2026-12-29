# Giving Ocelot the new values

30 December 2026, Melbourne. Start at `a7ea0e60`.

Two new paths in Ozma `9480e11d` met the [line study](ocelot-linked-edits.md#check-how-often-those-six-lessons-help-elsewhere)
criteria. The six saved lessons produced nothing on either.
After that check we inspected the changes. These are guided exercises.

## Change a scoring expression

The developer supplied [two before and after examples](../evaluation/repository_coding/guided_ozma.py)
totalling 282 bytes. They show a membership bonus becoming a weight
that falls with position in a list. The names of the collection, item
and property all change across examples. The agent receives the original
JavaScript file in a separate process and no target positions.

* With `ternary_expression` the graph cannot bind the new expression
  as a whole. With `arrow_function/*` the lesson works on the examples
  but misses the more complicated function.
* With `ternary_expression/*` the graph can see which parts to reuse.
  It changed just line 11 of `discovery.js`. The file matched exactly.
  Applying the lesson again proposed no further edits.
* The new ranking check from Ozma failed on the parent. With the
  generated patch all four Node tests passed. The agent neither
  wrote nor saw those tests. The study handled one expression in
  a single file of a 33-file commit.

## Instructions for a table

In the second file each change adds a different label to a list
inside a string. One goes at the beginning and three go at the end.
The first example cannot supply the other three labels. Can a teacher
provide the four values once each and teach the operation separately?

```mermaid
flowchart LR
 A[Observe paired edits] --> B[Match a key shared by both records]
 A --> C[Find which new value appears in the second edit]
 C --> D[Learn order and separator]
 B --> E[Replay each complete pair]
 D --> E
 E --> F[Reload and supply new values]
 F --> G[Ask which matching record to edit]
 G --> H[Check new record and untouched neighbours]
```

Use the existing paired lesson interface and graph operations. Teach
from unrelated records first. Change the separator, the order, the
key or the source in a matched pair. Test an ambiguous explanation,
Unicode, an existing label, malformed output and contradictory evidence.
The adapter can check syntax and exact round trips. It must never
choose a join, a key or an edit. Keep the examples, values, selected
sites and response from the agent separately countable. Test the
result on the scenario list in Ozma, including unrequested rows.
