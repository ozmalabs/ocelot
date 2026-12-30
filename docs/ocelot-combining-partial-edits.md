# Can two failed changes justify trying a third site?

30 December 2026. Starting point `cfdc9f4c`.

A rush price must rise while two callers keep paying the basic
rate. The [original experiment](ocelot-joint-edits.md#results)
found no solution when both guarantees were explicit. Without
the second guarantee the proposed patch passed the supplied tests
and broke the reseller price.

In the first layout, asking for both guarantees gives four pairs.
Two fail the price check. Of the two that fix it, one fails only
the partner check and the other fails only the reseller check.
They share the price edit. This is a reason to try another
combination. Whether it works still needs a measurement.

## Research and plan

[EvolRepair](https://arxiv.org/abs/2604.02134) studies grouping
repairs by behaviour and combining complementary evidence in a
language model system. We can use the names of failed tests on
versions the graph already requested. No model is involved here.
[Research on indivisible multi-location bugs](https://qixin5.github.io/files/pdf/research/fse24detecting.pdf)
also raises a question about what a successful combined change
establishes. Did its parts actually need each other? Test the
strict subsets on the same source under the same requirements.

```mermaid
flowchart TD
 A[Teach two edits] --> B[Observe single placements]
 B --> C[Test disjoint pairs on the original]
 C -->|Passing pair| D[Keep the existing result or ambiguity]
 C -->|All failed| E[Compare the failure sets of pairs with one common site]
 E -->|Missing evidence or insufficient budget| F[Withhold]
 E --> G[Test the two remaining sites without the common change]
 E --> H[Test the three together]
 G --> I[Require one complete solution and no passing subset]
 H --> I
 I --> J[Repeat the exact version and recheck every observation]
 J --> K[Check independent behaviour and saved feedback]
```

* Keep both lessons, the ordinary two-step commands and the
  existing limit of ten sites per lesson. Budget at most 100
  combinations in total. Avoid partial comparisons at the limit.
* Require a shared placement, three disjoint source ranges and
  two partial results. Each must fix an original failure. Their
  remaining failures must be nonempty and disjoint. An unchanged
  failure, a tied choice or a passing smaller change gives no
  reason to widen the proposal.
* The graph chooses what to measure and what to confirm. The
  adapter copies only the requested source ranges and returns
  the test observations. Test changed inputs, missing or altered
  evidence, interrupted confirmation, reverse order, removed rules
  and contrary feedback after restart.
* Repeat the six price layouts and both orders with the old tests,
  the missing guarantee and the two guarantees. Compare explicit
  and learned requests. Record the extra work and any losses.
  Investigate a separate example from sibling history and keep
  instruction, task exposure and independent checks distinct.
