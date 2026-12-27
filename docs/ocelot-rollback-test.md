# Writing a test when the requested behavior already works

27 December 2026. [Nine subjects](../evaluation/reports/ocelot_transfer_20261227/worked/nine.json)
all led to clarification. The [review](../evaluation/reports/ocelot_transfer_20261227/worked/nine-review.json)
found a changed path in the first ten leads for six of nine subjects.
Three changes touched existing production files. A production file was
in the first ten for all three and first for two. The original
[selection rule](ocelot-loop-summary.md#test-transfer-on-the-next-sdk-updates)
picked only `5f5f5055`, an SDK rollback check.

The new test and the layout suite already passed all 15 methods on
the original code. The frozen editor tried no edits
[in either condition](../evaluation/reports/ocelot_transfer_20261227/worked/nine-tests.json).
Only after that did we check the production diff. It clarifies a comment.
The rejected write can already leave a new leaf in the open transaction.
The batch must look untouched after the error escapes.

## Plan for the guided test

The existing regression writer requires a class fixture in `setUp`. The
SDK builds a temporary store inside each test. Extend the explicit
test plan to borrow that setup and check the intermediate and final
state. Keep repair mode read-only on tests. We have inspected the
upstream test and comment. This is a development case.

Three ideas guide this experiment. The [Hypothesis stateful testing
guide](https://hypothesis.readthedocs.io/en/latest/stateful.html#invariants)
checks invariants at transitions. [e-Otter++](https://research.ibm.com/publications/heterogeneous-prompting-and-execution-feedback-for-swe-issue-test-generation-and-selection)
uses executions against candidate implementations to assess generated
tests. [Mutation-guided test generation](https://arxiv.org/abs/2501.12862)
targets specific concerns with deliberately changed implementations.
Here we can measure the proposed test with small local changes in
disposable guests. A new passing test alone tells us little.

```mermaid
flowchart TD
 A[Freeze the two control runs] --> B[Specify the state before failure and after reopening]
 B --> C[Bind a local fixture and the production methods]
 B --> D[Specify independent fault cases]
 C --> E[Build a test and a separate comment edit]
 E --> F[Check on a different transaction API]
 D --> G[Compare original suite and both added tests]
 F --> G
 G --> H[Recheck previous edits and document the limits]
```

* Reuse a sibling's small setup, including the parameter loop, context
  managers and seed write. The instructor specifies the new inputs,
  error and observations. Accept literal data and bound names only.
  Reject ambiguous fixtures, calls that cannot bind, modified evidence
  and conflicting names. Show the borrowed inputs and assertions.
* Test one successful sibling write followed by a failing write.
  Check that the failure came from that operation, an expected item
  was actually stored, and pending writes still match their earlier
  state. Let the same error escape the transaction, reopen the store
  and compare the original version and database contents.
* Correct an adjacent prose comment in a separate step. Check the
  executable syntax tree and all other bytes. Repeat the plan and
  expect no further edits.
* In isolated copies only, try a premature refusal, a wrong payload,
  lost pending changes and a commit on the error path. Compare the
  earlier suite, the generated test and the upstream test on the same
  inputs. Record which changes each catches, including detection by
  older tests and any cases that never exercise a fault. No production
  fault is installed in a sibling checkout.

## Results

The [plan](../evaluation/repository_coding/transfer/rollback.json)
takes 704 bytes after conversion from JSON to instructions, including
a comment correction. The test step alone takes 486 bytes and
generates the same test. The editor at `c10f2b9c` declined the
combined request. The new editor added one test method and changed
one line of prose. Repeating the plan required no further edits.
The comparison applied
both patches to temporary files, checked the resulting bytes, then
compared Python syntax before and after removing the added method.
Both plans [replayed after restart](../evaluation/repository_coding/transfer/README.md#replay-each-plan-on-two-files)
with only the two parent files. In the test-only result, the production
entry in `revisions` has equal hashes and no `updated` content.

The [recorded results](../evaluation/reports/ocelot_transfer_20261227/worked/rollback.json)
hold the implementation constant across the three test conditions.
The old suite has 14 methods. Adding either test brings the total to
15. Each of the three suites passed on the original implementation.

| Change in a temporary copy | Older tests detecting it | Generated test | Upstream test |
| --- | ---: | --- | --- |
| Charge one extra block up front | 0 | Detected | Detected |
| Replace the new payload with zeros | 0 | Detected | Detected |
| Clear the pending writes when the quota runs out | 0 | Detected | Detected |
| Commit when the transaction raises | 2 | Detected | Detected |

The generated test checks the identity of the exception so that an
error during setup or the earlier write cannot satisfy the assertion.
The old suite caught the last fault in both grouped writes and
repeated-leaf rollback. The new observations add coverage of three
other mistakes. These are selected fault cases inspired by the
requirement. The experiment does not measure how often the editor
finds naturally occurring problems.

### What transfers

The [ledger example](../tests/test_repository_rollback.py) uses different
class, method and parameter names. It omits the database and final
verification options. The generated test failed when a rejected debit
committed a new version, when it erased a pending credit and when a
different write raised the same error. The original balance check
continued to pass. This example checks the mechanism on a second API
we wrote during development.

[Try the SDK plan](ocelot-coding-ability.md#test-rollback-after-a-failed-write)
or [repeat the comparison](../evaluation/repository_coding/transfer/README.md#recheck-the-rollback-test).
The [fixture reader](../runners/coding/src/operations/regression/rollback/fixture.rs)
accepts a single seed assignment in a versioned transaction within
a store context. It can borrow a nonempty parameter loop, a subtest
and a temporary directory. The [API check](../runners/coding/src/operations/regression/rollback/api.rs)
looks for direct imports, a class factory and opener, a context manager
yielding a local writer, and compatible call parameters. Discovery reads
the corresponding module even for a test-only request.

The [renderer](../runners/coding/src/operations/regression/rollback.rs)
expects one pending entry after the first staged write. The snapshot
is a shallow copy. For small SQLite fixtures, `sqlite` names a connection,
a table and an imported helper whose first result supplies a row key.
It compares the newly added row's first column to that key, then
compares the database dump after reopening to the original dump.
`verify` optionally calls the store's own check with the initial version.
This does not compare physical disk layouts. Review the fixture and
the expected state. Dynamic imports, wrappers, mutable nested values
and large stores may need a different test.
