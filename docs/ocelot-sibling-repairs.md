# From an upstream test file to a reviewed repair

27 December 2026. The [SDK module run](ocelot-suite-observation.md)
replaced 22 method names with three files. Does the same workflow
transfer to other repositories? Start at `be41d9c7`. We have inspected
some prior commits and the existing [Ozagia example](ocelot-coding-transfer.md#results-on-the-ozagia-cycle-change).
This study uses local historical maintenance changes. It cannot measure
the time a developer would save on a new request.

## Scope and order

A count of top-level test files at the five pinned tips informed the
choice of interface. A file can use more than one style. The first
function column counts files defining a synchronous top-level function
starting with `test`. The next counts files importing pytest, even
inside a function. The last counts files declaring a class with a
literal `TestCase` or `unittest.TestCase` base.

| Project | Tip | Files | Function | Imports pytest | Direct unittest |
| --- | --- | ---: | ---: | ---: | ---: |
| Ozagia | `bf25ddf6` | 660 | 659 | 544 | 1 |
| SDK | `1b7fbe3f` | 338 | 127 | 122 | 212 |
| Ozma | `c10d1d44` | 234 | 148 | 188 | 22 |
| OzmaOS | `79a23f6c` | 64 | 1 | 1 | 63 |
| Studio | `d95aa38a` | 4 | 0 | 0 | 4 |

We counted files, history sizes and change sizes before this plan. No
individual candidate was selected from that count. The earlier Studio
browser work stays separate from this Python study.

```mermaid
flowchart TD
 A[Count local test styles] --> B[Observe explicitly selected pytest files]
 B --> C[Check fixtures, changed inventories and isolation]
 C --> D[Try the unchanged Ozagia portfolio file]
 D --> E[Freeze the editor and selection program]
 E --> F[Find reproducible changes in the five histories]
 F --> G[Seal answers before reading any selected patch]
 G --> H[Compare applied edits and count omissions]
 H --> I[Address a recurring failure on development tasks]
 I --> J[Repeat the fixed tasks and earlier controls]
```

## Test interface

Use pytest's [three-phase protocol](https://docs.pytest.org/en/stable/reference/reference.html#pytest.hookspec.pytest_runtest_protocol).
Measure a test failure only in its call. A fixture failure, skip or
expected failure cannot establish either a pass or the intended failure.
[Disable plugin autoloading](https://docs.pytest.org/en/stable/how-to/plugins.html#disabling-plugins-from-autoloading),
ignore project configuration and conftests, and keep only explicitly
named modules. Use trusted test files and a bounded copy of installed
pytest support code. Bind that copy to the suite. Execute only inside
the existing disposable guest. Preserve the cost limits and leave
selection, comparison and release of edits in the native graph.

On the known Ozagia cycle task, allow all 15 pytest functions from
`tests/test_portfolio.py` in the changed revision. Keep the original
subject and 32-trial budget. No generated wrapper, individual names or
expected labels. Report the first answer, whether it matches the
production bytes and fresh verification. Keep the two extra graph
checks separate from search.

## Historical comparison rules

* Use first-parent non-merge changes through the tips above. Exclude
  revisions already named by full hash in the earlier coding reports,
  evaluation programs or Ocelot documentation. This reduces overlap.
  It cannot show nobody has seen a revision. Keep the domain exclusions
  of the earlier transfer work. Screen out sensitive or unrelated work.
* Require one modified existing Python implementation under
  `src/ozagia/`, `python/ozma_sdk/`, `controller/`, `scripts/` or
  `tools/`, respectively. Require at least one addition and one
  deletion and at most 64 changed lines there. Require a changed
  `test_*.py` file with additions directly under `tests/`,
  `conformance/suites/python/`, one of `controller/tests/`,
  `tests/unit/`, `tests/unit/controller/`, or the corresponding
  script or tool directory. Record outside changes. Supply all
  eligible changed test files. No edits to the tests. For a flat
  import root omit copies of the selected test files from the
  production inventory. Use the same import root for all trials.
* Prefer unittest for files with only direct unittest classes. Use
  pytest for other test files. Order by SHA-256 of
  `ocelot-sibling-modules-1/` followed by the full commit ID within
  each project. Take up to three reproducible cases per project.
  Require a failure and at least one pass on the original, identical
  outcome names on a traced repeat, and every method passing with only
  the reference implementation replaced. Count prior exclusions and
  unsuccessful setup. Keep any project with zero admissions visible.
* Give the editor the eligible original files and the commit subject,
  first alone and then with observations from the supplied files.
  Cap candidate execution at 32 trials and each request at 300 seconds.
  Save answers before inspecting individual patches. Retain every
  admitted task and any timeout, error or request for clarification.
  Compare exact production bytes and rerun the tests on applied edits.
  Tests visible to search give no independent credit. Other files and
  the full commit remain outside the success claim.
* After sealing, select a recurring limitation for development. Use a
  renamed or perturbed control and keep a case where the operation
  should be withheld. Count any later repairs separately. Do not
  change the scores of the earlier comparisons.

## Ozagia portfolio result

With the [original pytest file](ocelot-coding-ability.md#run-a-pytest-file),
the editor from `5c54029b` reproduced the same exact change as the
[earlier three examples](ocelot-coding-transfer.md#results-with-no-supplied-questions).
The subject alone still required clarification. The test file supplies
a full problem statement in executable form, including a distinguishing
case that the earlier editor needed to ask about.

| Run on 1,311 eligible parent files | Pass | Fail |
| --- | ---: | ---: |
| Original implementation | 14 | 1 |
| Candidate checking the edge kind | 15 | 0 |
| Competing change | 13 | 2 |
| Repeat of the first candidate | 15 | 0 |
| Review after restart | 15 | 0 |

The [record](../evaluation/reports/ocelot_transfer_20261227/pytest-portfolio.json)
binds the reviewed source, suite and patch hashes. The [driver](../evaluation/repository_coding/transfer/pytest_portfolio.py)
also loaded the saved proposal for a separate review on two older
graph checks. The 64 edge combinations caught the original fault and
passed with the change. A disconnected graph still passed. Both
checks had been used in earlier development. Neither took part in
this search. No claim is made about new tasks from this example.

## First answers

The [selection](../evaluation/reports/ocelot_transfer_20261227/history/selection.json)
ran twice and produced identical bytes. The program at `8ba8b288`
identified 319 prior full revision IDs. The history scan applied the
scope, size and domain exclusions before attempting these setups.
After admitting three cases in a repository it stopped trying setups
there. The untried 72 changes have no outcome.

| Repository | Eligible | Tried | Unavailable | No prior pass | Reference incomplete | Admitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ozagia | 68 | 20 | 11 | 2 | 4 | 3 |
| SDK | 10 | 10 | 8 | 0 | 0 | 2 |
| Ozma | 1 | 1 | 1 | 0 | 0 | 0 |
| OzmaOS | 32 | 8 | 4 | 0 | 1 | 3 |
| Studio | 0 | 0 | 0 | 0 | 0 | 0 |
| Total | 111 | 39 | 24 | 2 | 5 | 8 |

Unavailable includes missing or failed imports, unavailable fixtures,
skipped checks, suites outside the collection limits and incomplete
executions. Reference incomplete means that replacing the one production
file did not pass the same set of checks. All 283 methods across the
eight admitted tasks ran on both snapshots. The original had 91
failures. Five tasks used pytest and three used unittest.

The [sixteen answer records](../evaluation/reports/ocelot_transfer_20261227/history/first.json)
were committed at `15407aa3`. The [assessment](../evaluation/reports/ocelot_transfer_20261227/history/grade.json)
uses that exact file. [Reproduction steps](../evaluation/repository_coding/transfer/README.md#five-sibling-histories)
describe how to preserve the private answers.

| Condition | Target first | Target in ten | Proposed | Exact production matches |
| --- | ---: | ---: | ---: | ---: |
| Subject | 0/8 | 4/8 | 0/8 | 0/8 |
| Subject and full test files | 2/8 | 6/8 | 0/8 | 0/8 |

The checked runs also used a Python import root, which restricts the
search. Rank counts a file even if the suggested function is wrong.
Seven checked requests reached candidates in the right file and used
31 trials each. Of 217 attempts, 115 regressed a prior pass and 102
left a failure unresolved. The remaining request needed an absent SDK
entry point. Its failure reached no editable implementation statement.
All first answers requested clarification.

## Development plan after opening the answers

Two OzmaOS changes update a string in a report validator. In one case
the status changes. In the other a marker gets a prefix, and the rest
of a split string must be preserved. Both original files offered
hundreds of alternatives, with no candidate for the required literal.

1. Add an explicit permission to read the supplied test files as
   examples, with a narrower task of aligning one literal in a
   rejection condition. Keep this separate from ordinary test
   observation. Use the same files as before. Supply no key name,
   suggested value, implementation path or changed line.
2. In Rust match a literal dictionary to multiple checks of the same
   receiver. Require two agreeing fields and one unambiguous string
   difference. Locate the last comparison reached before the exception
   in a failing check. Record the example, fields and failure evidence.
   Keep all checks, receivers, statement structure and other strings.
3. Probe both known changes with the original budget, alongside the
   third OzmaOS case that needs multiple edits. Exercise renamed
   examples, conflicting records, missing context, an unreached
   comparison, new positive and negative reports and fresh review.
   Keep the first scores fixed.

## Development results on report fields

[Try a repair from two Git revisions](ocelot-coding-ability.md#compare-a-failing-record-with-a-trusted-test).
Each request used the original subject and import root, the same test
file and all 246 original files. `--tests-at` separates the selected
flat test from the parent. `--repair-records` gives the editor read access
to that file. These are additional instructions. We picked this mode
and built the operation after seeing the failures. All eight first
answers above remain closed.

| OzmaOS change | Failed before | Trials | Passing on repeat | Original passes preserved | Production match |
| --- | ---: | ---: | ---: | ---: | --- |
| `3f493b0b` marker prefix | 25 | 2 | 46/46 | 21 | Exact |
| `ffebf8fd` status | 26 | 2 | 46/46 | 20 | Exact |
| `66e24f1a` multiple edits | 34 | 0 | No proposal | Unmeasured | No |

The two repairs are consecutive revisions of **one validator**.
They share the same rejection line and fixture structure. In both,
six failing traces reached the exception. The last reached comparison
in each trace matched the only differing field. Nine other fields
agreed. The editor changed a single quoted token. Each proposal passed
a complete candidate run and confirmation. The [replay program](../evaluation/repository_coding/transfer/record_checks.py)
then applied the diff in a disposable directory, compared the result
to the historical file and verified the saved proposal in a fresh
process. The [record](../evaluation/reports/ocelot_transfer_20261227/history/records.json)
retains the matches, tests, and withholding reason.

Five extra methods per proposal were hidden from search. They used the
upstream report builder and were written after inspection. A variation
with a different process number failed on the original and passed on
the edit. The validator still rejected a missing field, a suffix,
a list in place of the string and a changed store revision. A separate
check confirmed rejection of the former value. The status example
already exercised that rejection in an upstream subtest.

The graph records the test digest and evidence for each match. When
the fixture contains competing full records, the condition shares its
line with another term, or a failed trace continues past the suspected
field, the editor has insufficient evidence for that match. It can
still be misled by a coincidental example or incomplete tests. Review
the proposed contract before using the patch.

The [next experiment](ocelot-linked-fields.md) kept the multi-edit
miss and tested one follow-up answer. Its result is recorded separately.
