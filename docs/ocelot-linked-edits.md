# Learning what change follows an edit

30 December 2026, Melbourne. Start at `9e797566`.

On [other branches of the five histories](ocelot-local-questions.md#result),
we found no new correct edits beyond the reviewer's answers.
Consider a new public argument. A second edit might pass it into
a helper. Duplicating the declaration would be wrong.

[A Structural Model for Contextual Code Changes](https://arxiv.org/abs/2005.13209)
represents the change itself when predicting a related edit.
Here the graph can already isolate what changed in one record
and learn a relation between two records. Can it learn a relation
**between two changes** using those same operations?

## Experiment

```mermaid
flowchart LR
 A[Mark two pairs of related changes] --> B[Isolate what was added at each site]
 B --> C[Learn how the second addition depends on the first]
 C --> D[Rebuild both changes in each pair]
 D --> E[Save and reload]
 E --> F[Supply a different first change]
 F --> G[Find compatible locations]
 G --> H[Choose where the second change belongs]
 H --> I[Check the patch and behaviour]
```

* Start with additions that preserve all existing fields. Keep their
  surrounding evidence. Require at least two distinct first changes,
  a variable that carries across and exact replay. A different
  spelling on the right can be learned from examples. Do not
  hardcode argument names, call syntax or a forwarding template.
* Test the graph on records outside programming first. Check
  unrelated records, repeated evidence, an unaccounted output,
  different teachers, a contradictory example, withdrawal, a
  target that already has the value and independence from a
  second agent. A selected address cannot make an unsupported
  prediction valid.
* Give a developer a way to name the pairs and the new first
  edit. Require an identified destination before releasing a
  patch. Use the same paths, source checks and Git previews as
  other working lessons. Treat target selection as instruction.
  Check after a restart with new names and other files.
* Revisit the parameter and forwarding examples identified after
  the comparison, including Ozma `bb566c62` and `411119bf`. Keep
  these in development. Count teaching pairs and destinations
  alongside results. On a separate small program test the default
  and explicit overrides and show that omitting the proposed edit
  breaks the behaviour.
