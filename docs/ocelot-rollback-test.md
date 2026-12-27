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
