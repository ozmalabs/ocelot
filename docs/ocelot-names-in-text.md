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
