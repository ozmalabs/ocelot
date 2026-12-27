# A clarification for related fields

27 December 2026. Start at `17648f1e`. The third [inspected OzmaOS
request](ocelot-sibling-repairs.md#development-results-on-report-fields)
requires several related changes in a validator. A single record shows
the current values. Replacing constants with those numbers would leave
the same problem on the next update.

## What to learn from existing work

[Auto-Join](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/autojoin-fullversion.pdf)
uses row pairs to infer transformations that relate data from different
tables. Here the examples will serve as a check on a proposed link
between two fields. Require multiple distinct pairs and repeated uses
of each pair. Preserve existing identity and type checks.

[Ask or Assume?](https://arxiv.org/abs/2603.26233) studies how agents handle
missing requirements in repository tasks. [ClarifySDK](https://arxiv.org/abs/2612.04314)
tests whether questions elicit the information needed to finish a task.
Use the distinction between identifying a gap and solving the original
problem. Measure the first request, the information supplied on the
second and the proposal's behavior on values the editor never saw.

## Plan and acceptance

```mermaid
flowchart TD
 A[Freeze the current miss and inputs] --> B[Find a repeated relationship in the failed validator]
 B --> C[Check against at least two example pairs]
 C --> D[Ask which values the contract permits]
 D --> E[Reopen the same sources and tests with a short answer]
 E --> F[Read and check both inputs and update every linked use]
 F --> G[Reconstruct the edit and require two full passes]
 G --> H[Verify after restart with changed and inconsistent reports]
 H --> I[Replay the earlier single-field cases]
```

* Retain the original [first answers](../evaluation/reports/ocelot_transfer_20261227/history/first.json)
  and the subsequent [record experiment](../evaluation/reports/ocelot_transfer_20261227/history/records.json).
  Treat this as development. The target patch and upstream tests are known.
* Keep the subject, all 246 original files, the same named test file
  and 32-trial limit. Allow one clarification naming the link and its
  positive-integer constraint. Supply no Python code, new variable names,
  line numbers or target file. Keep the test source separate.
* Require an executed rejection, a unique binding in a conjunction,
  pre-existing local checks of both identities and a complete example
  with consistent values. Require one atomic edit and refuse ambiguous
  pairs, name conflicts, changed evidence and incomplete coverage.
* Verify every changed byte and all 58 upstream checks after restart.
  Try different positive values, equal values, invalid types,
  missing values and disagreement at each destination. Exercise
  differently named records in the regression suite.
* A human authored the clarification and extra checks after reading
  the change. Measure any reduction in instruction size separately
  from success on unseen tasks or a developer's time saving.
