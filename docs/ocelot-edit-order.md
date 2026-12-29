# Which change can make progress first?

30 December 2026. Start at `f9bb5dd2`.

The [fixed suite](ocelot-checked-sequences.md#results) accepted
five Studio lessons in one order and stopped when movement came
first. The [same problem in Python](ocelot-checked-sequences.md#what-weak-evidence-misses)
kept six price changes from succeeding. The order is often
known only to the person who has already solved the problem.

## Plan

```mermaid
flowchart TD
 A[Accept an explicit request to try a different order] --> B[Find the first unused lesson untried on these bytes]
 B --> C[Try single edits and pairs against the fixed suite]
 C --> D{One nonregressing improvement}
 D -->|Yes| E[Stage it and validate the whole history]
 D -->|No progress, tie or no applicable change| F[Keep the current file]
 D -->|Evidence changed or failed review| G[Withhold every change]
 E --> B
 F --> B
 B -->|No further progress| G
 B -->|All steps used, all tests pass| H[Confirm the entire patch and check earlier reviews]
```

* Preserve the exact order by default. Require an explicit opt-in
  to postpone steps. Retain supplied priority among available steps.
  Let the graph choose the next request. Never retry a blocked
  lesson on the same version. Do not infer progress from the number
  of steps taken. Do not ignore a failed review, a stale file or a
  missing check. Recheck the chain of evidence after any postponement.
* Every instruction must succeed once. One new file can make all
  remaining lessons eligible again. With at most eight steps the
  longest possible history has 36 attempts plus a final confirmation.
  Give no credit for an incomplete sequence. Keep exact identities
  for repeated instructions and the actual order of the completed
  lessons for checking earlier feedback.
* Compare supplied order and permission to reorder in six small
  Python layouts. Include a fresh saved session, disabled rules,
  missing information, a chain with only one workable order and
  cyclic requirements that block each other.
* Separately try **all 120 permutations** of the same five Studio
  lessons. Use a fixed set of tests and report actual changes, run
  cost, reasons for stopping and how often the previous proposal
  was recovered. Compare strictly ordered runs on the same inputs.
  Grade proposals independently, including any different outputs.
  This measures sensitivity to an instructor's ordering on one
  known task. No instruction or example is inferred from the
  historical patch during selection.

## Results

[All 120 orders](../evaluation/reports/ocelot_native_20261229/edit-orders.json)
were tried once each way from a reloaded session at `0e8f594b`.
No run knew how another had ended. This is one inspected task
on one Studio file with ten demonstrations, five supplied
instructions, no positions and one fixed suite of 15 checks.

| Supplied order | With permission to postpone | Number of orders |
| --- | --- | ---: |
| Complete | Complete | 15 |
| No progress | Complete | 55 |
| Incompatible improvements | Complete | 10 |
| No progress | Blocked | 25 |
| No progress | Incomplete | 10 |
| Incomplete | Incomplete | 5 |

Allowing postponement recovered **80 of 120 orders** including
the 15 that already worked. In 25 cases none of the remaining
steps could advance the current file. In 15, steps made progress
but failed to resolve every check. Ocelot does not backtrack over
an earlier successful edit. The two modes took 4,839 and 14,934
suite invocations respectively. A single order cost 16–79 runs
when fixed and 58–248 with permission to retry. All 95 complete
previews reproduced one file byte for byte. It differed from
the historical change in three defensive expressions. Its digest
matches the [independently graded proposal](ocelot-checked-sequences.md#results)
and the repeated 15-check suite passed.

The [separate browser and unit runs](../evaluation/reports/ocelot_native_20261229/order-independent.json)
on that one distinct output matched the earlier results. The
first repeat timed out waiting for a download in the additional
second-press check. An unchanged rerun passed normal and WebGL
browser checks, the second-press check and 141 unit tests. Five
unit tests were skipped.

All six reversed Python instructions recovered their expected
files. The other 48 cases had the same final decisions, including
six proposals that broke a caller absent from the supplied
checks. Invocations grew from 336 to 522 across the 54 cases.
Giving the tests every important requirement remains essential.

## Try changing the order

In the [two-instruction example](ocelot-checked-sequences.md#try-two-instructions),
add `--allow-reordering`. The checker can now try a later step
when the first gives no improvement. Omit the flag when the order
matters. The [sequence tests](../tests/test_practice_sequences_migrated.py)
include a reversed chain of eight changes, ties and prior failures.
At most 36 attempts can be made with eight steps. Each can cost
one original measurement plus ten singles and 45 pairs. Including
the final confirmation the upper bound is 2,017 calls.

On a later file Ocelot can [use a saved observation about
order](ocelot-learning-order.md#results). This also needs the
flag. Reuse can waste checks if the dependency changes.

To repeat, use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises),
trusted Node code, Python tests and Bubblewrap.

```bash
work="$(mktemp -d)"
python -m evaluation.repository_coding.edit_orders ../ozmastudio "$work/orders.json" \
  --proposals "$work/proposals"
```
