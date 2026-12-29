# Learning from a review of the combined change

30 December 2026. Start at `ac5db4ed`.

In [six generated cases](ocelot-checked-sequences.md#what-weak-evidence-misses)
an untested caller caused a regression. A direct preview already
accepts [reported checks](ocelot-check-feedback.md#record-a-check).
The submitted request now identifies a series with a separately
confirmed final file. The reviewer should be able to challenge the
same proposal without attributing the failure to a particular step.

## Plan

```mermaid
flowchart LR
 A[Confirm every step] --> B[Read back the final diff and versions]
 B --> C[Match earlier counterexamples]
 C -->|Known failure| D[Withhold the proposal]
 C -->|First proposal| E[Independent review]
 E --> F[Compare original and final checks]
 F --> G[Attach the outcome to this sequence]
 G --> H[Save and reload]
 H --> A
```

Reuse the same comparison and reporting interface. Accept only
an actual preview, exact original and revised snapshots, the same
test suite and identical check names on both sides of the review.
Allow a different review suite from that used to prepare the
proposal. Remember the combined outcome for those ordered lessons,
instructions and bytes. Never infer that an individual lesson was
wrong from evidence about the combination alone.

Reproduce the six missing-control cases. Submit the held-out
check, save and reload, then repeat the original weak suite.
Change one condition at a time and verify which counterexamples
still apply. Test duplicate submissions, independent successful
reviews, altered records and removal of the comparison rules.
