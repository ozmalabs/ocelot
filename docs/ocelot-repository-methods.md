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
