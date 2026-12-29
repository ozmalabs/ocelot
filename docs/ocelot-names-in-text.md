# When a value also appears in text

30 December 2026. Starting graph `eb615645`.

The [comparison on other methods](ocelot-learning-in-place.md#first-comparison-on-different-revisions)
offered no changes. One missed example in Ozma `916d3b81`
repeated the same edit inside two different methods. Each time a
name in the new description came from the original expression.
Reading smaller units exposed the calls, but neither declarations
nor their value fields yielded a question from a single example.
The revision is now a development case.

[Gulwani’s work on spreadsheets](https://www.microsoft.com/en-us/research/publication/automating-string-processing-spreadsheets-using-input-output-examples/)
uses examples to learn string programs. Here the problem is narrower.
Can a graph that already moves values between fields also move one
into a word position in newly supplied text? A reviewer can tell us
whether a specific word should change with the input.

## Plan

```mermaid
flowchart LR
 A[Identify an addition] --> B[Trace one changed value into a word]
 B --> C[Ask whether to vary it or keep the text fixed]
 C --> D[Learn and replay on the graph]
 D --> E[Test on new records and files after reload]
 E --> F[Replay the inspected history example]
 F --> G[Count proposals on other examples and controls]
```

* Start with one varying input and an addition that retains every
  original field. Require an unambiguous word occurrence, a stable
  position and agreement on the surrounding text. Verify against
  every demonstration. Require another observation before making
  a prediction. Keep an explicit negative answer.
* Check position, spelling, duplicate words, local bindings, quoted
  text, conflicting answers, scope after a restart and a separate
  example outside programming. Check the actual rendered result in
  a small program before and after the change.
* Measure the cost of choosing a more specific unit. Keep any success
  on the inspected example separate from its first result. No
  historical programs need to run.

## What changed

At `87c9c8af` the graph can ask a question after one pair of
observations. Give it the change from `open_file(book)` to
`open_file(book, "read book")` with `--unit 'call/*'`. In a new
call `open_file(memo)` the original value may also supply a word
in the new argument. The question has three possible answers.

| Answer | Second observation | Effect on a third call `open_file(sheet)` |
| --- | --- | --- |
| `carry` | `open_file(memo, "read memo")` | `open_file(sheet, "read sheet")` |
| `fixed` | `open_file(memo, "read book")` | `open_file(sheet, "read book")` |
| `keep` | Protect `open_file(memo)` | No patch. May ask about the third call. |

Only the graph compares the fields, selects the origin and makes
these alternatives. The adapter checks both rendered choices with
the parser. After a positive answer, the graph learns from two
examples, replays both and restricts the immediate preview to the
sites shown. The [CLI test](../tests/test_code_practice_migrated.py)
saves the question, answers it in a new process, applies the diff
to a copy and runs it. A later process can transfer the lesson to
another file. Two independent edits also suffice. The same
[graph tests](../tests/test_binding_transfer_migrated.py) transfer
a destination into a shipping label.

This is one varying field in a specified unit, one insertion and a
single complete word separated by ordinary spaces. The name may
use ASCII letters, underscores and digits. A repeated origin,
a second occurrence, a substring or a new name already present
in the added text blocks the transfer. Double spaces and non-ASCII
surroundings are preserved. The graph compares local bindings where
the adapter has them. Python provides those facts for named scopes.
A successful syntax check by itself says nothing about behaviour.

## Replay on the 79 method examples

Using the same working copies, we tried the value of a declaration
in JavaScript and Rust and the right side of an assignment in Python.
We chose these views after inspecting the Ozma example. The
[driver](../evaluation/repository_coding/field_views.py) records
[all options](../evaluation/reports/ocelot_native_20261229/values-replay.json)
from separate reloads before [grading](../evaluation/reports/ocelot_native_20261229/values-replay-grade.json).

* 74 files changed outside that view or had no aligned units. One
  had two edits in this view and exceeded the one-example budget.
  Three eligible controls produced no question.
* In Ozma `916d3b81`, `--unit 'let_declaration.value/*'` revealed
  48 expressions. After seeing line 140 the graph asked about line
  157 and listed 158 too. `carry` reproduced the entire file.
  `fixed` reused the first name and would have produced two wrong
  labels. `keep` protected the example and proposed nothing.
* **One further edit** was predicted after one human choice. The
  other edit was the teacher's answer. Both were inside a single
  remaining method. Historical programs were never executed.
  This case had already been inspected. The earlier 0 of 23 on
  uninspected method edits stands.

Picking a smaller unit by hand solved a specific problem. It left
75 files outside the comparison. The next question is whether the
graph can identify an appropriate unit from the edit.

## Repeat

Use the [method inputs](ocelot-learning-in-place.md#repeat), then run

```bash
python -m evaluation.repository_coding.field_views "$study/methods" --submit "$study/values.json"
python -m evaluation.repository_coding.field_views "$study/methods" --submit "$study/values.json" \
  --grade "$study/values-grade.json"
```
