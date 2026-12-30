# What if the rest of a historical file no longer compiles?

31 December 2026. Start at `8216e42d`. Six roles in the
[method replay](ocelot-naming-a-method.md#reading-a-qualified-name-at-71f5bd4b)
lost their lessons because one or both historical modules could not
be read by today's Python compiler. The same thing happened in
[the earlier function replay](ocelot-finding-a-role.md#additional-teaching-after-a-compiler-refusal).
Replacing the instructors' examples helped, but it also changed
what Ocelot could learn from.

## Why separate the readings?

These tasks ask for a particular change to a named part of a
historical program. In the method replay, seven teaching examples
had thirteen affected snapshots. The compiler rejected old syntax
such as Python 2 `print` statements elsewhere in the modules.
In all thirteen, the **entire class** containing the selected
method compiled under Python 3.14.10. A passing compiler check on a
class alone cannot establish what the original program did.

A teacher should be able to point to a complete class or function
in an old commit without first fixing the whole historical codebase.
The working source has a different job. A proposal must still
survive the full existing checks on that source. Keep these cases
separate, require an explicit historical example and expose the
narrower evidence to the instructor.

## Plan

```mermaid
flowchart TD
 A[Keep the original teaching pairs and all misses] --> B[Record the failing source lines and top-level bounds]
 B --> C[Verify the requested field and the complete enclosing definition in the graph]
 C --> D[Read the unchanged bytes of each full definition with its line offsets]
 D --> E[Require compiler and scope checks on both definitions]
 E --> F[Bind the limited evidence to the saved examples]
 F --> G[Try both orders on the original 210 method requests]
 F --> H[Return to the 98 function requests with their original teachers]
 F --> I[Reject errors inside the definition and any incomplete working files]
 G --> J[Compare exact edits, whole files, accidental changes and repeats]
 H --> J
 I --> J
```

Only use this evidence for instructed `--from-commit` field lessons
with `--unit auto`. Parse both whole modules with the grammar first.
Use the same Git object and file checks as before. Require a
diagnostic strictly outside the outer definition and exact agreement
on the kind and name enclosing the field. Do not remove a failing
method from a class, rewrite the source, assume a missing binding,
or apply a proposal to part of a broken file.

Use the original splits including failures. Save each response before
grading. Separate the result on the already inspected methods and
functions from [the first independent check](ocelot-separate-library-check.md).
Compare the new rules on the independent material as a regression
test only. Keep unsupported examples in the denominator even if the
selected field or a teacher itself could be replaced by hand.

## Baseline

On the graph at `8216e42d` the 210 method answers were byte
identical to [the earlier replay](../evaluation/reports/ocelot_native_20261229/named-methods/library-initial.json).
The [98 original function requests](../evaluation/reports/ocelot_native_20261229/historical-scope/functions-initial-grade.json)
used a qualified instruction when needed, with the enclosing name and
both spellings, **without** substitute teachers. They gave seven exact
edits with or without locations. Rejected examples prevented
lessons for 76. All 77 [new-library answers](../evaluation/reports/ocelot_native_20261229/separate-libraries/roles-named.json)
also matched the frozen file byte for byte. All groups with targets
had supported lessons in that set.

## A separate method sample

Freeze the rules and selector at `06794468`. Repeat the
[method selection](ocelot-naming-a-method.md#method) with
[the sixteen other histories](../evaluation/reports/ocelot_native_20261229/separate-libraries/pins.json)
and the published library exclusions. The histories have already been
used for studies of top-level functions. This is a new selection of
methods in those same projects. Check for any shared commits. Avoid
claims of independence from prior research. Keep both teaching orders
and both location conditions, all refusals and every completed file.
Save responses before scoring. Report the original selection size,
the target count, the number of different edits, and separate exact
isolated and complete files. No replacement examples or second
attempts on a miss.

```bash
study=evaluation.repository_coding.transfer.role_history
pins=evaluation/reports/ocelot_native_20261229/separate-libraries/pins.json
folder="$(mktemp -d)/methods"
python -m "$study" "$libraries" "$folder" --libraries --pins "$pins" --members
python -m "$study" "$libraries" "$folder" --run named --auto --named
python -m "$study" "$libraries" "$folder" --run reverse --auto --named --reverse
for run in named reverse; do
  python -m "$study" "$libraries" "$folder" --grade "$run"
done
```

## What changed at `06794468`

The adapter exposes the first compiler diagnostic, the raw byte
bounds, line numbers, kind, name and digest of the outer declaration.
The [graph](../scripts/practice_units.py) compares the two readings
with the named declaration it selected. When a module fails the
compiler check, the diagnostic must be outside the definition. The
[adapter](../domains/code_practice.py) then verifies the extent and
digest against the full syntax tree, compiles the complete item and
reads its symbols at the original line offsets. This second check
matters because the module's first error can hide a later error in
the definition itself. The CLI reports this limitation to the
instructor.

The saved example carries an edge to its original comparison. The
graph checks the edge, owner, evidence and lesson on replay. A first
test showed that checking the pattern alone let the graph learn it
again without the missing evidence. The [regression tests](../tests/test_practice_historical_scope_migrated.py)
now remove the scope or an edge after a restart. The graph must
withhold the preview. The tests also put errors in a different method
of the same class and before the entire definition. A class with
any invalid method is still unusable.

A definition cannot establish the state of its original module.
Imports, globals, future directives and execution of other top-level
code can all affect its meaning. Use the result as a demonstration of
a syntactic change. A proposed edit still requires a readable working
file. A whole declaration lesson still requires both original modules.

## Original teachers

| Requests | Exact before | Exact now | Whole files now | Different now | Withheld now |
| --- | ---: | ---: | ---: | ---: | ---: |
| [210 methods](../evaluation/reports/ocelot_native_20261229/historical-scope/methods-grade.json) | 10 | 56 | 8 | 0 | 154 |
| Same methods with positions | 10 | 59 | 10 | 0 | 151 |
| [98 functions](../evaluation/reports/ocelot_native_20261229/historical-scope/functions-grade.json) | 7 | 8 | 0 | 0 | 90 |
| Same functions with positions | 7 | 8 | 0 | 0 | 90 |

All replies on both the original and finished files agreed after
reversing the [method](../evaluation/reports/ocelot_native_20261229/historical-scope/methods-back.json) and
[function](../evaluation/reports/ocelot_native_20261229/historical-scope/functions-back.json) teachers.
No completed file was changed. The 77 responses in the other
function study still matched their original file byte for byte.

* All seven method examples became readable. 68 requests still lacked
  a usable lesson, down from 151. Six needed a different layout.
  For 62 more, Ocelot could not assign a meaning to one of the
  instruction words.
* Of the six unreadable function examples, one became usable. The
  other five had invalid syntax inside the selected function. Two
  of those failures were hidden by an earlier unrelated error.
  Missing lessons still account for 74 of 98 requests.
* The original global replacements matched 81 methods and 38 functions.
  They made different edits on 129 methods and 60 functions. None
  of the comparisons runs the historical program. The alternative
  [teacher set](ocelot-finding-a-role.md#additional-teaching-after-a-compiler-refusal)
  remains a separate experiment.

## Results on the other histories

The [selection](../evaluation/reports/ocelot_native_20261229/historical-scope/separate-selection.json)
retained 248 changes from 8,848 file pairs across the sixteen histories.
It assigned 50 to teaching, excluded three and left 195 requests.
Of all 248 changes, 28 shared a commit with a prior selection in
these libraries, including 24 target requests. The questions and
first answers were fixed at `777b5203` before grading.

| Method | Exact isolated edit | Of those, entire file | Different edit | Withheld |
| --- | ---: | ---: | ---: | ---: |
| [Name and spellings](../evaluation/reports/ocelot_native_20261229/historical-scope/separate-named-grade.json) | 79 | 7 | 0 | 116 |
| Also locate the unit | 81 | 7 | 0 | 114 |
| Replace every matching string | 75 | 22 | 120 | 0 |
| Leave the file alone | 0 | 0 | 0 | 195 |

All 195 outcomes agreed when I [reversed the examples](../evaluation/reports/ocelot_native_20261229/historical-scope/separate-reverse-grade.json).
No repeated edit on a completed file. Without positions, 44 needed
clarification, 48 returned no change and 24 were refused. Ten of the
79 matches were on commits shared with earlier samples. That leaves
69 matches in the other 171. Rich accounted for 31 of all 79,
APScheduler for 16 and Joblib for 12. The selection required each
instructor's question to specify both spellings inside one named
method. It says little about generating a fix from an issue.
