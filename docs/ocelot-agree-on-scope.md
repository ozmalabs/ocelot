# Editing only where two interpretations agree

30 December 2026. Start at `d5d95d03`. The
[scope study](ocelot-scope-question.md#result) found eight
constructed tasks where two plausible scopes had no useful
distinguishing site in the file. We still had evidence for
changes that belonged to **both**.

For example, the teacher swaps the arguments of two calls and
changes the callee. Both calls appear on the right of assignments.
A third call in another assignment fits either reading. An unrelated
standalone call stops the previous agent offering this third edit.
Removing that unrelated call can let the graph save just one of
the two readings. On a different file the choice might matter.

[Selective classification](https://jmlr.org/papers/volume20/17-147/17-147.pdf)
studies when to withhold a prediction given competing explanations.
[Choose, Don't Label](https://arxiv.org/abs/2604.08792)
uses questions to distinguish behaviours shared by groups of
programs. Try a narrower form here. Separate the question about
a specific site from evidence that both interpretations support
a change elsewhere.

## Plan

```mermaid
flowchart LR
 A[Two accounts of the same examples] --> B[Compare the fields and their boundaries]
 B --> C{Does an actual match distinguish them?}
 C -->|Yes| D[Ask about the occurrence as before]
 C -->|No| E[Keep both requirements on the lesson]
 E --> F[Observe both memberships on each new input]
 F --> G[Consider only the shared occurrences]
 G --> H[Reparse and verify membership]
 H --> I[Restart and try a file that separates them]
```

1. Use the existing graph operations. Require the same examples,
   result fields, value routes and expansion of children. Show
   which interpretations remain. A rendering order must never
   decide where the edit applies. Keep a real disagreement open
   for the existing question. Do not infer agreement from missing
   observations, from equal counts or from spelling alone.
2. Test new occurrences where just one interpretation holds. Cover
   counterexamples, explicit targets, nested calls, another document,
   removal of evidence and save and restore. Check another kind of
   record too. Do not let an explicit address widen the lesson.
3. Compare with the [previous 135 first responses](../evaluation/reports/ocelot_native_20261229/frame-auto.json)
   using the [same protocol](ocelot-scope-question.md#reproduce-the-study).
   Check every patch and question, including the 69 controls. Run
   both sets of scope answers separately. Expect no change to the
   six historical files with work left. The 35 missing sites in
   the eight ties are a development target.
4. Freeze the rule and try a different edit on a new file after
   restart. Exercise both the CLI and the coding profiles. Check
   the effect of removing the relevant rule. A joint match can
   still be wrong about intent and behaviour.
