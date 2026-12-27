# Derive two properties from a calculation the code already makes

27 December 2026. The [latest SDK review](ocelot-working-example.md#a-later-sdk-sample)
selected `d8e6a3f4` at parent `7421a910`. The subject found the right
module first and produced no edit. Its change spans 45 added and
removed lines in the production module. We have read the parent and
the four new test methods. Keep the production diff closed until the
guided proposal and behavioral checks are recorded.

## Plan

[SliceMate](https://arxiv.org/abs/2507.18957) studies how to isolate
the code affecting a value. [EM-Assist](https://llm-refactoring.github.io/)
pairs a suggested extraction with static analysis in the IDE. Use
two ideas here. Work backwards from a named quantity to its inputs
and check the selected statements before generating any code. Keep
the operation in the Rust editor and give the instructor control over
which loop, unit and result names to use.

```mermaid
flowchart TD
 A[Freeze the subject and a request] --> B[Trace the measure and inputs]
 B --> C[Check a new operation on unrelated examples]
 A --> D[Build independent checks from the parent API]
 C --> E[Seal the guided patch]
 D --> F[Compare parent and proposal]
 E --> F
 F --> G[Open the upstream implementation and compare behavior]
 G --> H[Run earlier checks and record the limits]
```

The parent counts branch visits. At the leaf level the same positions
matter but the unit changes with the layout. Repeated content can
occur at different positions. A short final leaf can contribute less
than a full unit. Predict both the count and the sum without opening
the source again. The estimate is a frozen dataclass. Keep its fields,
constructor, serialized shape and earlier branch calculations intact.

The editor at `3b371697` also declined this 119-byte request against
the whole eligible parent corpus. Use that request for the trial.

```text
Summarize span over positions at width from unit as writer_leaf_reads and writer_leaf_bytes in estimate_sparse_rebuild.
```

* Find the factory by declaration and follow its return to the
  dataclass. Identify the selection of positions, the span consumed
  per position and the starting unit in the source. Map the original
  inputs to stored fields by constructor position. Ask if dependencies
  are missing, ambiguous or require unsupported effects.
* Exercise an unrelated factory and bad inputs. Inspect the native
  evidence, repeat the edit on the result and check that conflicting
  edits or stale calculations are detected.
* Use the same trusted, isolated Python observer for the four new
  methods, existing layout and sparse-estimate tests, and additional
  checks comparing predictions with actual reads. Include different
  leaf widths and short leaves. No edits or test runs in the sibling
  checkout. Record missing resources and failures on the parent.
* A guided success here is development on one known task. The
  unaided result stays at zero of seven. Keep any later correction
  separate from the first measured guided proposal.

## Guided results

The [first proposal](../evaluation/reports/ocelot_transfer_20261227/worked/leaf-proposal.json)
preserved the 12 passing checks and fixed all four new ones in a
saved review. A larger run including six new checks went from 36
passing and ten failing to 46 passing. Only then did we open the
[upstream version](../evaluation/reports/ocelot_transfer_20261227/worked/leaf-reference.json).
Its 46 results agreed. The implementations differ. The editor made
a tuple of every selected length and recomputes it on each access.

After that comparison, we added a second form. It recognizes a range
and a clipped final length and counts extra points outside the range
once. It uses the original reduction for unsupported runtime values.

```text
Summarize intervals of span over positions at width from unit as writer_leaf_reads and writer_leaf_bytes in estimate_sparse_rebuild.
```

This [second proposal](../evaluation/reports/ocelot_transfer_20261227/worked/leaf-cost.json)
also passed 46 checks. Both versions and upstream agreed on 3,204
generated input combinations. For an 8 MiB edit crossing 2,049 pages,
the median peak allocation measured with `tracemalloc` across five
runs on a detached result was 223,848 bytes for the first proposal,
928 for the interval form and 440 for upstream. These numbers describe
that machine and input. The checks assume ordinary integer operations
and stable stored inputs. The editor cannot prove purity of Python
operators or that recomputing a selection is always cheap.

## Recover the instruction from public checks

On the same parent, `8517b663` with the subject, trusted layouts test
and trusted leaf test, `--repair-records` and a two-trial budget had
eight passes and four failures. Each failure reported the same missing
attribute after executing the factory return. None had a failure frame
inside the module. The editor tried zero changes. Both the source
solution and the checks are now known. This is a development test of
how much instruction the operator has to supply.

```mermaid
flowchart TD
 A[Pin the parent and trusted public examples] --> B[Require one failed attribute and one expected pair]
 A --> C[Find the factory return in every failing trace]
 B --> D[Bind the count and sum to the same example]
 C --> E[Find a unique selection and unit recurrence]
 D --> F[Rebuild the existing checked instruction]
 E --> F
 F --> G[Exercise an unrelated case and deliberate mismatches]
 G --> H[Run two fresh trials and inspect the evidence]
 H --> I[Compare the patch and run the wider checks]
```

Keep the opt-in boundary for reading example source. Use the two
attribute names and the relation between assertions. No expected
numbers or test expressions should enter production. Preserve the
original test-free baseline, include a run with test text withheld
and reject ambiguous bindings before spending a trial.
