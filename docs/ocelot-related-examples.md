# Can Ocelot find related examples in a mixed lesson?

29 December 2026. Start with `e3916f86`.
[Marking related edits](ocelot-record-transfers.md#results-of-grouping-the-last-two-examples)
helped in two revisions. [Blue-Pencil](https://www.microsoft.com/en-us/research/publication/on-the-fly-synthesis-of-edit-suggestions/)
identifies repeated edits during an editing session.
[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
learns a transformation from related examples. The question here is
whether Ocelot can recognise useful evidence in a collection of
demonstrations after a single transformation failed.

## Plan

```mermaid
flowchart TD
    A[Keep all demonstrations] --> B[Try the ordinary lesson]
    B -->|Consistent| C[Use the existing preview]
    B -->|Conflicting answers or explicit exceptions| D[Withhold]
    B -->|Unexplained change| E[Group the demonstrated replacements]
    E --> F[Look for one repeat with distinguishing input fields]
    F -->|Ambiguous| D
    F -->|One supported group| G[Replay using that group]
    G --> H[Check the distinguishing fields on new cases]
    H --> I[Report the scope of any preview]
```

* First try to explain everything. Never ignore a contradiction, a
  protected example or a question about a supported rule. Restrict the
  second attempt to an explicitly named kind of record.
* Group changes by the exact typed fields they removed and added. Use
  only a group with two distinct inputs that share a prefix distinguishing
  them from **every** other demonstration. Reject ties. Check that prefix
  on each new case. Keep all examples in the evidence for this decision.
  A later correction can invalidate the grouping.
* Require independence from example order. Test lack of a distinguishing
  prefix, a counterexample, a second supported group, persistence, changed
  evidence and suppression of an essential operation. Test a body outside
  programming first.
* Replay the [three-demonstration comparison](ocelot-record-transfers.md#how-much-does-identifying-related-examples-help)
  on all 37 files, with and without marking the last two examples. Report
  wrong predictions and changes to controls. Compare with the published
  numbers before inspecting responses. All of these are development data.
* For a separate check, fix the rules before generating a new composite
  task from the pinned tips. Mix edits of different kinds in different
  orders. Compare with the full lesson before this change and a teacher
  explicitly selecting the related pair. Evaluate all three on the same
  files. Separate this constructed exercise from recorded changes.
