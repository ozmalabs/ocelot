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

## First observations

The three eight-lesson controls matched their saved responses
byte for byte at `1f4ab11d`. The equal and varied ten-lesson
conditions gave identical submissions for the
[52 sibling cases](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/siblings-initial.json)
and [72 later cases](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/later-initial.json).

**Both ten-lesson runs stopped on the earlier 78.** On case 33,
Markdown `2e0962ef`, `slugify` forwarded its last parameter in the
middle of a call. Another positional argument followed. The graph
inserted a new keyword between them. The compiler refused that
ordering. Another candidate had already been measured, so the
examiner refused to hide this as an unreadable input. There is no
score on the first full 78 in either condition.

In an isolated regression test the new keyword interrupted a
comparison that should still have measured the other positional
candidate. In two other tests the inserted keyword preceded
unpacking. The compiler permitted this, but the contents of the
unpacking were unknown. Keep both kinds of ambiguity out of the
comparison. Verify a trailing comma, a subsequent keyword with a
nested value, both possible lesson orders, the compilation checks
and every prior response. Repeat the complete comparison from the
beginning. Keep these repeats separate.

## Repeating after checking argument order

At `09e49ca1` the graph follows the call's immediate children after
the matched argument. A new keyword can follow a positional
argument if the list ends there or the next argument is named.
A nested keyword inside a positional argument gives no such evidence.
Unknown unpacking at that boundary blocks the addition. Eleven
focused tests passed, including the six that failed before the change.

Both ten-lesson conditions now finished. Their answers were
byte-identical on all three selections. The two completed initial
submissions above were unchanged. The [earlier 78](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/first-replay.json)
are the first complete repeat after the interruption. The table
counts a function once if any attempted edit matched. A reading
is one run of the examiner. Multiple attempts can reach one function.

| Selection | Lessons | Functions tried | Distinct edits | Readings | Exact functions | Whole files |
|---|---:|---:|---:|---:|---:|---:|
| [Siblings](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/siblings-initial-grade.json) | 8 | 9 | 9 | 140 | 5 | 0 |
| 52 cases | 10 | 9 | 11 | 148 | 5 | 0 |
| [Earlier libraries](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/first-replay-grade.json) | 8 | 13 | 13 | 208 | 3 | 1 |
| 78 cases | 10 | 14 | 16 | 220 | 3 | 1 |
| [Later libraries](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/later-initial-grade.json) | 8 | 5 | 5 | 164 | 0 | 0 |
| 72 cases | 10 | 13 | 16 | 208 | 4 | 0 |

The four newly matched functions included Cattrs `override`.
[Testing that wrapper](ocelot-teaching-a-constructor.md)
revealed two additional requirements. Keep the original result of
zero on the 72 as the independent measurement.

Run the same examiner twice with each selection. Give the reader
its saved submission only after the writer has finished.

```sh
python -m evaluation.repository_coding.transfer.keyword_history \
    "$repos" "$selection" "$answers" --expanded --factories --record-refusals --ordinary equal
python -m evaluation.repository_coding.transfer.keyword_history \
    "$repos" "$selection" "$answers" "$grade"
```

Use `--ordinary varied` for the second arm. Omit the option for
the eight lessons. The selections are the
[52](../evaluation/reports/ocelot_native_20261229/keyword-history/forward.json),
[78](../evaluation/reports/ocelot_native_20261229/argument-placement/16-first.json) and
[72](../evaluation/reports/ocelot_native_20261229/separate-libraries/parameters-selection.json) saved requests, respectively.
