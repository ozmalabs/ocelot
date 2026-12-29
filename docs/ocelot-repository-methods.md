# From a missing method to a reviewed decision

The goal is to let a reviewer specify a policy without writing all the
Python that reads the state, joins records, handles invalidation and
preserves existing behavior. Use the two most recent Ozagia requests at
`8947400b` for development. Both changes and their tests have been opened.
They cannot measure performance on a new request.

## Why this approach

* [CodePlan](https://www.microsoft.com/en-us/research/publication/codeplan-repository-level-coding-using-llms-and-planning/)
  treats repository editing as a dependency problem. Here those dependencies
  include arguments, record keys, the read order and which results are still
  valid when a later read changes. Link them to the new method and check
  the bindings again in the proposed source.
* [ReqClarifyBench](https://arxiv.org/abs/2610.13022) separates eliciting
  requirements from implementing them. [Ding](https://arxiv.org/abs/2610.30635)
  identifies details required by tests that the ticket can omit. A method
  name and call shape may come from an example. A reviewer still chooses
  the policy, including the fallback on unexpected state.
* [Req2Test-Bench](https://arxiv.org/abs/2610.36584) measures whether tests
  detect behavioral changes. Check a deliberately changed policy and a
  missing stability check, even if the unmodified proposal passes.

## Work order

```mermaid
flowchart TD
  A[Pin parent sources and trusted tests] --> B[Identify missing calls and passing controls]
  B --> C[Bind existing read methods and stable fields]
  B --> D[Separate policy choices from observable facts]
  C --> E[Generate ordered cases and check the completed method]
  D --> E
  E --> F[Repeat in a different class with other names]
  E --> G[Verify on a fresh journal and challenge missing checks]
  G --> H[Compose a selection with an independent review and preview]
  F --> I[Record limits and integration results]
  H --> I
```

## Baseline and checks

Use the Python sources under `src` from each parent with the trusted
`tests/test_project_runner.py` from its child. A disposable guest supplies
empty temporary homes, local Git fixtures and no network. These tests
exercise simulated project state. The editor never calls a live worker.

| Request | Parent | Test revision | Parent passed | Published passed |
| --- | --- | --- | ---: | ---: |
| Choose an action | `25ac8293` | `d30c2bb0` | 33/38 | 38/38 |
| Prepare a batch | `d30c2bb0` | `8947400b` | 38/41 | 41/41 |

The first method may only report a recommendation. A state change can
veto a positive decision. Existing partial evidence must stay distinct
from complete evidence. The second method must select before it filters
reviewed inputs, withhold incomplete batches and compare independently
obtained selections before returning. Both must preserve the existing
read-only result contract. A caller must still check current state before
taking any action.

## The first decision

At `6612aad1` the editor found the missing method on the class instantiated
by every failing test. The search covered 1,992 files. It obtained one
keyword argument and the returned keys from direct calls in the trusted
tests. The question named six possible states and two data fields.
No candidate ran until the reviewer supplied the policy.

The [recorded run](../evaluation/reports/ocelot_behaviour_20261228/decision.json)
used three separate CLI processes. After the 242-byte answer, all 38
checks passed twice and again after reopening the saved proposal. This
includes 33 passing controls. Giving the full instruction directly
produced the same patch. An identical repeat requested no edits.

The editor follows the bounded query's identity, revision and completeness
checks, the per-item version check, the relation between item keys and the
instance collection and a separate pause and cursor check. It reads
the rows for the completion test from the initial snapshot. The current
snapshot can invalidate the answer at the end. The evidence graph orders
the tests and their labels within a state. The engine checks the generated
method and the source witnesses again before release.

| Deliberate change | Published checks that failed | At least one additional check failed |
| --- | ---: | --- |
| Accept another project's items | 0 | Yes |
| Ignore the revision of a single item | 0 | Yes |
| Accept an unknown completeness flag | 0 | Yes |
| Omit the milestone | 1 | Yes |
| Treat partial evidence as complete | 1 | No |
| Skip the final cursor check | 1 | Yes |
| Report completion instead of planning | 2 | Yes |

Ocelot rejected all seven partial methods on replay. Six additional tests
use stub responses. The proposed method passed all six and the published
implementation passed three. The first three rows deliberately test
inconsistent responses that the real store might rule out. Review that
policy difference before adopting the proposal. The code does not prove
that arbitrary Python methods or objects are pure. An external state
change after the final read can still invalidate a result.

A separate [catalogue example](../tests/test_repository_decision.py)
uses different names, a different bound, a different state set and a
different policy. It also verifies refusal after changing the suite,
misbinding a comparison or removing an independent guard. Both examples
were used during development.

From the Ocelot root with the editor built, the native extension available
and a trusted Ozagia checkout next door, run the following in a fresh
output location.

```bash
OZMA_NO_LLM=1 python -m evaluation.repository_coding.behaviour.decision \
  --siblings .. --output /tmp/ocelot-decision.json
```

## A reviewed selection and an independent preview

At `bed949ff` Ocelot found the signature of `prepare_pack_jobs` from its
use in three failing pytest functions. One test assigns the result and
checks fields. The others include rejected calls. The planner and
validator already call a common selector. The planner adds one field,
the validator compares a mapping of selected identifiers to values, and
the preview returns the validated result. These relationships let Ocelot
identify the review argument, preserve the optional limit and recover
the arguments that come from the existing instance.

The reviewer chose which action allows preparation with the 26-byte
answer `Batch requires action plan`. This selects a state in the existing
decision method. It gives no permission to dispatch work.

The [batch run](../evaluation/reports/ocelot_behaviour_20261228/batch.json)
confirmed the answer with two executions and verified it again in a new
process. There were 38 prior passes and 3 fixes. An explicit instruction
gave the same patch. On a **separate consecutive run** Ocelot started at
`25ac8293`, produced the first method, used its own updated source for
the second request, saved and reloaded the question, applied the short
answer and reopened the proposal for verification. All 41 tests passed.
Both instructions still matched the combined program.

The steps in the graph enforce the following order.

1. Take an initial reading. Check the decision and reject reviews
   outside the policy.
2. Select across the whole policy, then require one review for every
   selected key. Filtering first could promote an unreviewed alternative.
3. Give the planner exactly those choices and reviews. Request a
   separate preview and check that both results agree with the original
   selection, including metadata.
4. Recheck state and return the planned result and preview. The generated
   code leaves the planner's return value intact.

| Injected fault | Published tests that failed | Additional tests that failed |
| --- | ---: | ---: |
| Skip the decision | 0 | 3 |
| Admit unknown keys | 1 | 0 |
| Filter before selecting | 0 | 7 |
| Supply every review to the scoped planner | 1 | 1 |
| Admit repeated keys | 0 | 1 |
| Ignore a changed plan | 0 | 1 |
| Ignore a changed preview | 0 | 1 |
| Skip the last pause check | 0 | 1 |
| Skip the final state comparison | 0 | 1 |

All nine malformed installations were rejected on replay. The proposal
passed the 41 published and nine additional checks. The published
method passed 48 of the 50. Two probes substitute a selector that repeats
a key or a planner that omits the jobs field. Ocelot explicitly raises
`ValueError` on both. The original collaborators may already exclude
both responses. These are extra expectations, separate from the ticket.

The [print order exercise](../tests/test_repository_batch.py) uses another
interface, including a different default and a different status field.
Tests challenge input reassignment, disagreement, order, stale state,
partial implementations and changed evidence after restarting. Matching
a Python call graph cannot establish the behavior of dynamically replaced
methods. Only use trusted examples and inspect every selected call.
These two historical Ozagia tasks and the invented examples are now
closed to independent scoring.

```bash
OZMA_NO_LLM=1 python -m evaluation.repository_coding.behaviour.batch \
  --siblings .. --output /tmp/ocelot-batch.json
```
