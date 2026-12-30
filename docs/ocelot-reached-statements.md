# Can a failed check supply all the words in a demonstrated change?

31 December 2026. The [seat exercise](ocelot-local-substitutions.md#which-changes-did-the-tests-detect)
exposed six failures on Ozma `503508f6`. Each reached a call on
an uninitialized value. Use the unmodified parent and the original
test file. The inspected solution in `7e0c325f` guards that call.
This measures one change in the implementation. The revision has
many other changes. Nothing here assesses a new HTTP server.

## First try

Two demonstrations teach `guard reader channel close` and
`guard line tune play`. In each a single call on a property becomes
conditional on the value of that property. Save and reload. With
`guard self _stop_event set` and no line number the graph already
produced the historical hunk. With `guard ? _stop_event set` or
`guard ? ? ?` it withheld the change. The earlier
[word comparison](ocelot-locating-words.md) returned
`unsupported_word` without requesting any tests. Its missing output
needed another observation of the same role. Here every word
can be read from one earlier statement.

## Plan

```mermaid
flowchart TD
  A[Recover each word's observed positions from the examples] --> C[Match complete groups in their context]
  B[Record the source line of each field] --> C
  C --> D[Repeat the tests with line observations]
  D --> E[Intersect locations reached by each failure]
  E --> F[Require one supported completion within budget]
  F --> G[Retest the original and proposed versions twice]
  G --> H[Require the tested patch to change the selected region]
  H --> I[Compare the historical hunk and run independent checks]
```

* Keep all inferences about roles, phrases, regions, test budgets and
  the proposed change in the graph. Reuse the tests and edit review
  path. No new editor, language model, hard-coded names or line hints.
* Require the instructor to supply the operation, demonstrate the
  effect and authorize checks on trusted code. Allow holes only for
  words recoverable in the input. Test a different operation, a
  different word order and a non-code record.
* Challenge with missing and contradictory traces, distinct uses,
  already passing tests, an output-only word, different context,
  insufficient budget, stale evidence and a wrong or incomplete fix.
  Track how often the answer is withheld.
* Test actual historical files. Measure an additional obligation that
  the passing suite could miss. Give the graph neither the finished
  file nor a lookup table of possible answers.
