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

## SDK exercise chosen after inspecting the history

We searched the last 2,000 first-parent commits per project at
[the same tips](ocelot-review-continuation-prompt.md#resume).
We used the [worked example filters](../evaluation/repository_coding/transfer/worked_inputs.py)
with three replaced lines, allowing adjacent changes and previous
exposure. We found eleven Python or JavaScript files. Inspection
identified one especially useful case. In SDK commit `3355b08c`
a caller can supply the text of a limit error. The layout module
changes one function signature and two uses of the original text.
Two other occurrences must remain untouched. This file was in the
[earlier sample](../evaluation/reports/ocelot_native_20261229/grade.json).
We know the intended result and will supply the demonstrations.

At `cfdc9f4c`, using `--within` on parameter lists and calls
gave `need_complete_sequence` and `need_grouped_record`. Teaching
the complete parameter list worked for the first lesson. For the
second, replacing a quoted message with a variable changes its
syntax kind. With the reader temporarily exposing both kinds,
two top-level examples still left the uses in functions for
review. Putting the examples in functions gave two proposals
and a question about the remaining two sites.

1. Let the instructor name alternative syntax kinds in one
   observation. Preserve the language, each kind, its surroundings,
   positions, and the exact bytes outside the selection. The
   parser must reread every proposed change. The graph learns the
   correspondence and decides which sites qualify.
2. Teach two small examples of each change. Reload the agent
   and try both orders with the two lessons alone. Give one
   check for each path through the function and retain the
   original behaviour as a control. Withhold each requirement
   in turn. Record the results **before** extending the graph.
3. Repeat the same protocol with the new rules. Compare exact
   module bytes, separate inputs and project tests. Also grade
   the parent and partial changes so a passing test cannot stand
   in for the repair. Other files in the commit remain outside
   this exercise.
