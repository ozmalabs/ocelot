# Can Ocelot supply the instruction as well as its words?

31 December 2026. At `b340fe5b` the teacher still chooses
`read ? ? as ?` or `choose ? over ? on ?` for the
[five-project exercises](ocelot-comparing-bindings.md). The
[operation comparison](ocelot-comparing-lessons.md) learns to
choose between changes to regions, but all its words must be
visible at a single site. We want one graph to consider both
kinds of lesson.

## Plan before trying it

```mermaid
flowchart LR
 A[Reload demonstrations] --> B[Read the roles of words in each lesson]
 B --> C[Order eligible instructions]
 C --> D[Observe the original twice]
 D --> E[Plan every competing instruction]
 E --> F{Do all the plans fit?}
 F -->|No| G[Explain what is missing]
 F -->|Yes| H[Test each requested direction both ways]
 H --> I[Check the measurements and lesson identities again]
 I --> J{Exactly one passing version?}
 J -->|Yes| K[Print a preview]
 J -->|No| G
```

1. Combine `--compare-lessons` and `--compare-bindings` on one
   file. Retain the earlier comparisons and the default limit on
   the scope of a package search. Recognize a displacement from
   input and output positions. One word can pass unchanged through
   the operation. Keep donors in the demonstrated context.
2. Do not split a budget between competing instructions by hand.
   Have the graph check the total before any edited version runs.
   A hard alternative with an unknown cost cannot be ignored in
   favor of an easy one. A lesson with no applicable word need
   not spend runs. Respect a request for traceback evidence.
3. Test competing operations on the same input, order changes,
   repeated words, a restart, a changed lesson, missing receipts,
   contradictory or incomplete coverage, unavailable graph rules
   and a budget one below the required total. Exercise the CLI
   on a small task with other operations in the same session.
4. Use the same two lessons for all five projects. Supply no
   operation, object, original spelling, replacement spelling or
   source address inside the file. Compare with operation-supplied
   results on the same 18 inspected alterations and 13 clean
   controls. Report cost, wrong patches and losses alongside
   recoveries. Continue to treat the test suites and one file per
   project as teacher inputs.
