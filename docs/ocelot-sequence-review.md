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

## Results

All [six additional caller checks](../evaluation/reports/ocelot_native_20261229/price-reviews.json)
failed on the proposed file and passed on the original. The same
review suite saw two repairs and two preserved prices in each case.
**After a restart the original weak tests still passed, but the
graph withheld all six proposals.** The earlier check that blocked
the change remained visible in the answer.

The agent needed the reviewer to supply the missing expectation.
It still evaluates the series before comparing the final proposal
with prior evidence. A change to the path, input or output bytes
or ordered lesson meanings is a new case. The same taught words
and an explicit choice of the corresponding lesson IDs share a
history. This evidence provides no repair for the hidden caller.

The [tests](../tests/test_practice_sequences_migrated.py) also
check that the individual changes are still available, an identical
review reuses the first comparison and later positive feedback
cannot erase a counterexample. Changing the suite within the
review, names, files or historical receipt invalidates it.

## Reproduce

Use the [same setup as the original trial](ocelot-checked-sequences.md#reproduce).
This command generates the trusted Python checks and compares
both versions in temporary directories.

```bash
python -m evaluation.repository_coding.price_sequences \
    "$work/reviews.json" --review
```

To challenge a proposal from `--sequence-edits`, use the
[ordinary review format](ocelot-check-feedback.md#record-a-check)
with the top-level request ID and the original and final file
digests. Use a separate session destination. Exit status 2 is
expected when a regression is recorded. Keep that saved session
for the next attempt.
