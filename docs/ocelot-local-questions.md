# Can the graph recognise a changed field in another position?

29 December 2026. Starting point `b30541b6`.

The [one-example study](ocelot-one-example.md) found only three
historical files where a second example finished the remaining
work. A class declaration, type annotation and call can contain
the same name in different positions. In Ozma `21b83239` changing
the declaration gave the graph no question about the annotation.

[Feedback-driven synthesis](https://www.microsoft.com/en-us/research/publication/feedback-driven-semi-supervised-synthesis-of-program-transformations/)
uses positive and negative judgements about other inputs alongside
demonstrated transformations. A [2026 study of transformation rules](https://arxiv.org/abs/2609.03592)
reports different results for applicability and correctness. Here a
candidate is useful only if the reviewer can recognise it, the graph
can learn from the answer and the new relation works elsewhere.

## Plan

```mermaid
flowchart LR
  A[Compare the two records] --> B[Isolate one replaced field]
  B --> C[Find the same field in a different position]
  C --> D[Ask about one occurrence]
  D --> E[Learn from the answer]
  E --> F[Replay every example]
  F --> G[Check the other positions]
```

* Reuse the graph's comparison of common beginnings and ends. A
  unique field replaced by a fresh field of the same kind can also
  appear in a different record. If the existing questions cannot
  help, ask whether the same replacement applies. No patch on the
  strength of this match. Keep the other fields intact.
* Require an address, respect explicit scope and negative examples,
  and recheck the evidence before accepting a saved choice. Check
  records outside coding, a restart, repeated fields, lookalikes,
  opposite answers and an independent behavioural example. An
  exact token match alone cannot establish symbol identity.
* Repeat the [same experiment](ocelot-one-example.md#repeat) and
  isolate what changed. Count extra questions on controls as a cost.
  Keep the first results even if the new behaviour is too broad.
* After development, freeze the graph and a separate historical
  selection procedure. Compare against `b30541b6` with the same one
  example and at most one answer. Freeze both sets of questions
  before the teacher consults the reference. Report overlaps and
  refusals. Exclude both instructed sites from credit.
