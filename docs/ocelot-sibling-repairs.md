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
