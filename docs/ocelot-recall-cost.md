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
