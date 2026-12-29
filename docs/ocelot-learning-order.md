# Learn which instruction helped another one

30 December 2026. Start at `0e8f594b`.

[Postponing an edit](ocelot-edit-order.md) sometimes lets a later
instruction solve a prerequisite. In a probe, Ocelot tried the
same unsuccessful first action again on a different file with new
values. It took seven measurements each time. Can it learn the
useful order and avoid two wasted measurements after a restart?

[Learning Lifted Action Models](https://proceedings.kr.org/2025/80/kr2025-0080-jansen-et-al.pdf)
and [NeSyAM](https://arxiv.org/abs/2609.25766) explore learning
about actions from incomplete observations. Here the agent has
a full history of requests but incomplete knowledge about why
a check passed. Success after another change is weak evidence
for trying that order next time. It cannot establish a general
precondition.

## Plan

```mermaid
flowchart TD
 A[One instruction is blocked] --> B[A different lesson makes progress]
 B --> C[The blocked instruction now works]
 C --> D[Confirm the entire file and retain the observation]
 D --> E[Save and reload]
 E --> F[New file, values and tests]
 F --> G{Permission to try another order}
 G -->|No| H[Keep the supplied order]
 G -->|Yes| I[Check the evidence against the live examples]
 I --> J[Discard conflicting preferences]
 J --> K[Try a supported earlier step first]
 K --> L[Measure every change on the new program]
 L --> M[Check the complete patch independently]
```

1. Record only an observed transition between distinct practices.
   One instruction must fail to make progress, another must make
   progress, then the same blocked instruction must succeed. Require
   consecutive observations, a confirmed complete proposal and
   current evidence. Do not infer a dependency just from the order
   in which two useful changes happened.
2. Prefer the enabling lesson only when both are identified once
   in a new request and reordering is permitted. Ignore contradictory
   observations and a prior sequence that failed independent review.
   Require a new test at every step and allow the preferred order to
   fail. Expose the evidence and the actual order.
3. Compare two identical saved starting sessions with and without
   that experience. Change the source path, names, layouts, numbers
   and test suite. Include tasks that require the opposite order.
   Report both saved checks and extra checks. Test removal of the
   learning rule, changed examples, repeated lessons, false earlier
   feedback, restart and a third problem after contradictory evidence.
4. Separately try transfer on a Studio task after a smaller exercise.
   Report the demonstrations, checks and ordering supplied in each
   case. Keep any inability to transfer visible.
