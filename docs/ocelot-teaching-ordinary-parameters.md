# Teach an ordinary parameter by example

31 December 2026. Freeze the graph at `90cf5949`. On
[the sixteen other libraries](ocelot-separate-library-check.md#parameters)
Ocelot reproduced none of 72 functions after eight lessons. I looked
at the nine changes that added arguments without otherwise changing
the body's syntax. Four passed a new optional parameter by keyword
and preserved all their old formatting. The direct demonstrations
either required keyword-only parameters, added a star, or passed the
new argument positionally. They did not show that convention.

## Plan

```mermaid
flowchart TD
 A[Keep the first result and all 72 cases] --> B[Add two lessons using unrelated functions]
 B --> C[Teach equal widths]
 B --> D[Teach unequal widths]
 C --> E[Use the same call observations and budget]
 D --> E
 E --> F[Repeat all 52 sibling and 78 earlier library cases]
 F --> G[Compare attempted edits, exact functions and complete files]
 G --> H[Check a real caller and a missing dependency]
```

Use the same five direct lessons and three factory lessons. Add
two pairs of examples, one with an earlier optional parameter
already passed by keyword and one with a required parameter passed
positionally. The instructor appends an ordinary `None` default and
passes the new option by keyword in both pairs. Use short examples in
the first condition. In the second, change only the second example
of each new pair by adding a leading parameter and passing it along.
Keep all code that performs inference unchanged. Give the exercise
the same 22 readings per case at most, including two controls.

Use all three existing selections, including every prior miss. A
simulated call reports a rejected keyword. The examiner keeps failing
even on a byte match. Count the attempts in those conditions.
A released patch would invalidate the experiment. Record each
arm before grading. As the new teaching reflects an inspection of
the later cases, keep these as development results. If an exact
function needs another edit in the same project, check both with
and without that supplied dependency before claiming a usable edit.
