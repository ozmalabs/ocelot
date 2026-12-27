# A second set of sibling changes

27 December 2026. The first [transfer study](ocelot-coding-transfer.md)
included eight sibling commits. A later fast-forward brought 41 more
SDK commits and 10 more Studio commits. The terminals showed the tips
and some aggregate file names during the update. The following plan
precedes inspecting individual subjects, diffs or new checks.
The editors never receive future Git history.

## Freeze and order

| Project | Last previously seen revision | New inclusive tip | First-parent changes |
| --- | --- | --- | ---: |
| ozma-sdk | `83fbca9419e943aa5746b320dc470bf4544e106b` | `1b7fbe3f85a761b1271b1e9d7bedf9be6e263891` | 41 |
| ozmastudio | `805e3949e3739e7e486c21e04e598c496faf96ae` | `d95aa38a6561f064ea1bacdba1b0de3108298541` | 10 |

Use the editor from `11e3489a7ce84d6c78c4bc91e937c8406d61e218`.
The saved debug binary has SHA-256
`d0009bb04e8ffe48ef2d003f7c6c7711900fae1faf82d8807885ec060655538d`.
Both histories are linear. OzmaOS, Ozma and Ozagia had no newer commits
at this pull. Keep the previous study and all library comparisons closed.

```mermaid
flowchart TD
  A[Freeze both ranges and the editor] --> B[Save each subject-only response]
  B --> C[Compare leads against the paths touched]
  C --> D[Choose a production change with checks in each project]
  D --> E[Try explicit guidance on the frozen editor]
  E --> F[Address missing operations and repeat the same request]
  F --> G[Compare exact edits and independently run the checks]
  G --> H[Publish costs, controls, omissions and test results]
```

1. Process all 51 revisions in chronological first-parent order within
   each range. Give a new native repair process only the subject and
   the standard eligible parent files, including HTML. Do not supply
   tests, prior repairs, instructions or tools to run code. Use the
   earlier 300-second limit and subject exclusions. Keep failures and
   unavailable entries in the denominator. Save the raw responses
   privately and commit their hashes before reading any reference diff.
2. Measure whether any changed parent path appears in the first ten
   leads. Report the denominator with at least one such input separately
   from all 51. Also measure the first editable production path in
   `python/ozma_sdk/`, `rust/src/` or `graph/studio/`. Count a proposed
   diff separately. Check that it applies and compare bytes. No output
   earns automatic correctness credit on this survey.
3. For supervised development take the newest non-excluded change per
   project that modifies one or two existing production files under
   those paths and also changes a test. Use `.py` and `.rs` for the SDK,
   `.mjs`, `.js` and `.html` for Studio. Count tests under `conformance/`,
   `rust/tests/`, `python/tests/` and `graph/tests/`. Limit the production
   diff to 64 added plus deleted lines. Record any outside files and
   check their role. If a project has no matching change, report that
   and study its closest available example separately.
4. Inspect the selected changes. Write one production request of up to
   1,024 UTF-8 bytes for each. It can name files, data, conditions and
   messages. Avoid supplying a whole implementation. Record its length
   and what it specifies. Keep the request fixed on the old and revised
   editors. Keep any failed first instruction. Count only production
   files explicitly handled. Never count a fixture or a separate test as
   generated unless the editor produced it.
5. Check the actual patch on the parent and compare production bytes
   with the selected revision. Require a relevant check to fail before
   the change and pass afterwards. Preserve at least one prior pass.
   Exercise a renamed or perturbed case when possible and test a
   conflicting input or a missing prerequisite. Keep the distinction
   between assisted reproduction, measured transfer and a first answer.

## First answers

[All 51 answer hashes](../evaluation/reports/ocelot_transfer_20261227/update-answers.json)
were committed in `191c2489`. [The review](../evaluation/reports/ocelot_transfer_20261227/update-review.json)
rechecks the parent corpus, order, subject and raw answer of every case.
All 51 subjects led to a clarification request. No subject produced a patch.
No change was excluded or unavailable.

| Project | Subjects | A changed path was in the input | First lead | Within ten | Changed production path in input | Production first | Production within ten |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SDK | 41 | 27 | 8 | 16 | 17 | 6 | 9 |
| Studio | 10 | 10 | 8 | 10 | 9 | 6 | 9 |
| Total | 51 | 37 | 16 | 26 | 26 | 12 | 18 |

A lead counts if its path matches any visible changed file in that
column, even if the named function or line is wrong. Fourteen SDK
commits had no changed path in the snapshot. The ten leads can include
multiple lines in the same file. This measures navigation. It gives no
credit for implementing a change.

The selection rule admitted ten SDK changes and nine Studio changes.
The newest in each group came first in the editor's path ranking.

* SDK `63a2cc34` to `e504a658` changes three production lines and
  adds a regression. It also updates `spec/prose/ozmapack.md` about
  initial serials and the limits of observing a single open file.
  Only the Python implementation is in scope for editing.
* Studio `202f8f25` to `d95aa38a` changes 15 production lines and adds
  browser checks for cancellation and removal during a drag. Only the
  JavaScript implementation is in scope for editing.

## Frozen supervised requests

[The initial runs](../evaluation/reports/ocelot_transfer_20261227/update-first.json)
use the same editor as the survey and the same complete eligible parent
snapshots. We saw the fixes before choosing these requests. Changes to
the editor from here on are development work on known examples.

* SDK gets the original 65-byte subject, the new failing test and
  two passing tests from the imported support modules. The observer
  runs the named methods on the package under `python/`. The first
  preflight also traced `test_three_sets_and_retained_empty`. That
  combination exceeded the observer's CPU limit. The method remains
  in the independent suite. No test code or execution limits changed.
  No production path, edit instruction or sample answer is supplied.
  The old editor tried 31 changes within the 32-trial budget and
  requested clarification.
* Studio gets the subject plus [two instructions](../evaluation/repository_coding/transfer/studio-drag.json)
  naming the drag state, collection, function, target and new field,
  including two comments verbatim. The instructions supply 318 bytes,
  396 with the subject and newline. The old editor could not interpret
  them. Browser tests are reserved for evaluation.

## Results on the same requests

The [revised answers](../evaluation/reports/ocelot_transfer_20261227/update-after.json)
use `e7e745e5`. The [checks](../evaluation/reports/ocelot_transfer_20261227/update-checks.json)
apply the displayed diffs to disposable copies of the parent files and
require the resulting bytes to equal the editor's proposal and the
upstream production file. [Run the commands](ocelot-coding-ability.md#check-a-changing-value-and-a-cancelled-preview)
to see both edits.

| Parent inputs | First supervised answer | Revised supervised answer | Separate checks |
| --- | --- | --- | --- |
| SDK, 1,015 files | Withheld after 31 trials | Exact Python file in four trials | One failure fixed, 21 passes preserved |
| Studio, 138 files | Unsupported instruction | Exact JavaScript file without execution during search | Firefox WebGL workflow passed, Node 145 passed and one skipped |

### SDK

The [native rule](../runners/coding/src/repair/invariants/snapshot.rs)
looks for a local function that compares two current readings on the
same optional object. Its caller stores an initial observation, does
some work and checks the observation again. Both readings can advance
together without changing that comparison. The rule derives the name
of a fresh local from the saved result and the field, saves the field
at acquisition and extends the equality check. It needs a failing
execution that reached the relevant statements and expected an
exception, plus a matching field name in the evidence. It rebuilds
the entire edit on the original syntax before admitting it.

The first trial passed. Two rival changes to a different comparison
failed. A fresh run confirmed the first change. All 22 methods from
the three trusted modules then passed, including 19 that were absent
from the search. This fixes the same-handle serial regression with an
unchanged head. It offers no guarantee about a replaced pathname or
an unrelated publication. The upstream prose and test were supplied
separately. Ocelot did not write them.

The [sensor example](../tests/test_repository_repair.py) changes the
names and uses a single object, a scalar read and a returned baseline.
Initially that last use was outside the editor's allowed syntax. The
revised rule permits returning the stored value. The test exercises
drift, a stable sensor, an absent sensor and an existing stale reading.
[Native controls](../runners/coding/tests/repair.rs) also check a
different list index, CRLF, incomplete traces, missing evidence,
shadowing, reassignment and mismatched observations.

### Studio

The [interaction operations](../runners/coding/src/operations/javascript/gesture.rs)
use the collection the function iterates over, the selected object and
its backup, the existing display mapping, and the redraw and cleanup
on cancellation. They infer the fields, case conversion and numeric
precision. The plan names the storage and supplies both comments.
Reapplying it gives an empty patch.

The upstream browser test failed on the parent because the inputs
kept the preview after cancellation. The unchanged test passed after
the patch, including WebGL checks at 1440 and 390 pixels, independent
display, workers and live subscription. The drag checks themselves run
at 1440 pixels. The [additional browser test](../evaluation/repository_coding/transfer/drag_effects.mjs)
uses multiple pointer moves, changes one input by hand, and replaces the
dragged object while retaining its node ID. Each row below runs a fresh
copy in Firefox.

| Version | Kept a later edit | Restored untouched inputs | Stopped dragging a replaced object |
| --- | --- | --- | --- |
| Parent | Yes | No | No |
| Applied proposal | Yes | Yes | Yes |
| Always restore inputs | No | Yes | Yes |
| Capture again on each move | Yes | No | Yes |
| Omit the membership check | Yes | Yes | No |

A separate [palette example](../runners/coding/tests/fixtures/palette.mjs)
uses two fields, different precision, lower-case lookups and identifiers
that collide with the editor's default locals. Node executes the result
and checks cancellation, ordinary completion, repeated moves and object
replacement. [Native controls](../runners/coding/tests/instructions.rs)
check duplicate handlers, partial changes, incompatible lookups and
occupied storage. Static selection cannot establish the behavior of
every external event listener. Restoration compares displayed strings.
An edit to the same string cannot be detected.

Both supervised examples were selected and inspected before implementing
the new rules. They establish specific mechanisms on known changes.
The frozen subject-only result remains **zero proposals in 51**.
There is no estimate of the share of future tickets these rules will
solve, or of the human time saved by using them.
