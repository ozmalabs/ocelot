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

## Results

The [observation and recall rules](../scripts/practice_order.py)
at `a5fc00a3` remember a blocked attempt that produced no
improvement or had no available edit. They ignore ties. The graph
checks the earlier receipt, the whole history, the demonstrations
and any later review before using the observation. A change in
that support during a run can withhold the preview.

On the Studio task, start with the same five lessons and ten
examples as [before](ocelot-checked-sequences.md#results). Supply
movement before recording the pointer ID. The first proposal
needed 108 calls to the 15-check suite. Then start again, teaching
the same lessons and giving Ocelot a [separate two-handler
exercise](../evaluation/repository_coding/order_learning.py).
A pen makes a stroke. A tap from a second pointer should leave
the stroke alone. Three tests observe the pointer ID and movements
of the original and second pointers. The first attempt to filter a
movement broke an existing check. Storing the ID first helped.
Ocelot found the complete change in seven calls to the small suite.

After a restart, that experience saved **29 calls** on Studio. It
avoided one run of the parent and 28 alternatives. Both sessions
produced the same bytes as the [earlier independently checked
preview](ocelot-checked-sequences.md#results). Counting the small
exercise gives 86 calls in place of 108. Tests have different
costs. These counts cannot establish wall time or developer savings.
No new Studio issue was solved.

On Python, the teaching exercise changed two stock values.
The new problems changed two prices among four functions. The
file, names, numbers and tests changed. Each cell below counts
complete suite invocations for six layouts, each from a freshly
loaded session. Each run included a final confirmation. Applying
each patch independently produced the planned file for all 36 runs.

| Dependency in the new program | No experience | After stock | After stock and an opposing example |
| --- | ---: | ---: | ---: |
| Same as stock | 72 | 48 | 72 |
| Opposite | 48 | 72 | 48 |

On this balanced exercise, recalling one order gave **no overall
saving**. A misleading order wasted four runs per file. Competing
evidence cancelled both preferences. The stock exercise took seven
runs and the opposing example took twelve. Both costs are outside
the table. The graph learned a preference between particular
lessons. It still cannot predict when their relationship changes.

## Reuse

Use `--allow-reordering` with a [checked sequence](ocelot-checked-sequences.md#try-two-instructions).
Save the resulting session with `--save-session` and give it to
`--load-session` on the next file. Permission to change order is
required again. Use `--explain` to see which earlier sequence
suggested an order and how each step fared. In JSON, `order_evidence`
gives the earlier sequence ID, lesson IDs and zero-based index of
the successful retry. `order` gives the actual zero-based step
indices in a complete preview. Repeated occurrences of either
lesson in the new request disable that preference. Other
instructions retain their supplied priority where possible.

[Saved measurements](../evaluation/reports/ocelot_native_20261229/order-learning.json)
include the comparison with and without the experience. To repeat
with the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises),
Node and Bubblewrap, use a trusted Studio checkout.

```bash
work="$(mktemp -d)"
python -m evaluation.repository_coding.order_learning ../ozmastudio "$work/order-learning.json"
```

[Removal and replay tests](../tests/test_practice_order_migrated.py)
cover the effect of new examples, inconsistent evidence, failed
review and disabling the ordering rules. A proposal can still be
wrong when the suite misses a requirement.
