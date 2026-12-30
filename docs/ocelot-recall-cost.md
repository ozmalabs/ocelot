# What a recalled program costs to retain

30 December 2026. Start at `4ba96c3b`.

The [well-formedness review](ocelot-coding-research.md#what-the-project-means-by-well-formed)
asks how many writes contribute to the task, how much evidence
survives and what the search costs. The [new recall operation](ocelot-recall-function.md)
tests zero candidates. We still pay for the graph it writes.

## First measurement

Learn `select` on three examples and confirm a fourth. Use
`select(order.names, counts, maximum)` in a new method. A fresh
use added **109 nodes and 105 edges**. It kept two temporary
syntax trees with 66 nodes, two executable copies of the same
21-node function and one trial. The next call repeats these
writes. Giving the limit a new name each time grew one checkpoint
from 438,148 bytes to 1,715,561 after 32 uses.

## Plan

```mermaid
flowchart LR
 A[Measure writes and saved bytes at 1, 32 and 256 uses] --> B[Translate both expressions on a temporary graph]
 B --> C[Compare a new reading with the confirmed expansion]
 C --> D[Link to the existing program after validating evidence]
 D --> E[Keep a use separate from a new confirmation]
 E --> F[Verify the caller again after restart]
 F --> G[Compare storage and repeat the expression tests]
```

Check that a different spelling with a different meaning still
fails and that a use cannot be promoted by changing which trial
is current. Retain the original source, the new site, the proposal
and the outcome for review. Keep the confirmed program and all
its measurements, including any later negative evidence.

## Result

The [repeatable exercise](../evaluation/repository_coding/recall_storage.py) uses the
SDK layout filter with four observations, then changes the file
name and local limit at each use. The [original run](../evaluation/reports/ocelot_native_20261229/recall-storage-first.json)
and [rerun](../evaluation/reports/ocelot_native_20261229/recall-storage.json) have equal proposal
digests at every checkpoint. The 257th proposal after a restart
matches the first. A contradiction then blocks further use.

| Uses | Original saved bytes | Revised saved bytes | Added nodes before / after | Added edges before / after |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 438,318 | 429,077 | 0 / 0 | 0 / 0 |
| 1 | 478,050 | 431,777 | 109 / 1 | 105 / 1 |
| 32 | 1,719,375 | 515,592 | 3,488 / 32 | 3,360 / 32 |
| 256 | 10,776,058 | 1,122,720 | 27,904 / 256 | 26,880 / 256 |

Subtracting the starting checkpoints gives 10,337,740 and
693,643 additional bytes over 256 uses, **93.3% less growth**.
This is a measurement of saved state on one workload. Translation
and verification still take work. A new site with an existing
program can also require a separate body for its baseline.

The [reader](../domains/function_practice.py) translates the
definition and the new caller on temporary native graphs. The
[release rule](../scripts/gen_function_practice_seed.py) checks the
fresh expansion against the confirmed body, runs the examples
and checks the inline expression. It links a successful use to
the program on the original trial. The new record keeps its site,
outcome and proposed change. It drops duplicate working values.
A failed comparison retains the two readings for diagnosis.
Only teaching can produce a new confirmation.
[Changing a pointer to a use](../tests/test_function_recall_migrated.py)
invalidates the next challenge and the next recall.

Run from the Ocelot root in the [usual setup](ocelot-coding-ability.md#learn-from-a-working-edit).

```bash
work="$(mktemp -d)"
python -m evaluation.repository_coding.recall_storage "$work/size.json"
```

Checkpoint sizes depend on the seed version and serialisation.
Compare growth within each run. Compare the proposal digests and
node counts directly across runs.
