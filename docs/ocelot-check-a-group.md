# Use trusted tests to locate a change inside a larger expression

30 December 2026. At `07aee70c`, [two edits and one answer](ocelot-moving-a-value.md#result)
recovered an Ozagia module. The teacher still had to choose two
sites and approve the interpretation of an unchanged literal.
[Checking single edits and pairs](ocelot-select-by-checks.md)
already works for several other kinds of lesson. Combining a
saved `--within` lesson with a checker raised a `ValueError`
before the first observation. The CLI also rejected the combination.

## Plan

```mermaid
flowchart LR
 A[Teach the two existing edits] --> B[Reload without specifying syntax or locations]
 B --> C[Observe the working copy on three supplied cases]
 C --> D[Reparse complete candidates and compare their groups]
 D --> E[Check all single edits]
 E --> F{Any complete success?}
 F -->|No| G[Check each pair on the original]
 F -->|Yes| H[Require a unique smallest passing choice]
 G --> H
 H --> I[Confirm the tested source matches the preview]
 I --> J[Repeat without tests and check for unintended learning]
 J --> K[Compare history and separate project tests]
```

* Use the earlier [working snapshot](ocelot-repeated-groups.md#ozagia-result)
  of `src/ozagia/core/rust_modules.py`. Supply three behavioural
  checks. One must preserve a binary. Two require test targets
  in different directory arrangements. Check a new package in
  an isolated copy of the parent repository for each run.
* Supply no extra file of examples, site addresses or answers.
  Run the [exercise](../evaluation/repository_coding/checked_groups.py)
  with the separate editor hidden. Keep the reference file, five
  upstream tests and six earlier nested-package checks outside
  selection. These include benchmarks absent from the three
  supplied cases. They exercise the same implementation and
  were known to the instructor.
* [Smith and colleagues](https://www.cs.cmu.edu/~clegoues/docs/smith15fse.pdf)
  examined how repairs can fit the tests that guided them.
  Compare a weak suite with the larger one. Preserve failures
  on further checks. Keep the tests and changed file bound to
  each result. A checked preview grants no continuing permission.
* Exercise ties, regressions, changing suites, repetition, missing
  rules, a lesson that needs more evidence and the CLI. Confirm
  that failures to finish a measurement cannot release a patch.
  Preserve normal behaviour when the teacher gives no tests.
