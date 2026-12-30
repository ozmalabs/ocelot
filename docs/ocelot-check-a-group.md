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

## Result

At `62f047bb` the [graph](../scripts/gen_binding_transfer_seed.py)
sent reconstructions to its existing [placement rules](../scripts/practice_placements.py).
The adapter reparses the entire candidate and compares each group
with the expected tree before testing it. A request for checks
can preview a unique success. It cannot record a new example.
A request without checks still asks for the teacher’s decision.

In the [recorded comparison](../evaluation/reports/ocelot_native_20261229/checked-groups.json)
each run started at the same parent, with the same two edits
already present. The teacher supplied executable expectations.
Ocelot received no further examples, site selections or answers.

| Checks available for selection | Versions tested including input | Selected lines | Upstream | Nested cases | Exact historical file |
| --- | ---: | --- | ---: | ---: | --- |
| Binary and one test file | 3 | 319 | 5/5 | 4/6 | No |
| Also test a directory entry point | 4 | 319 and 322 | 5/5 | 6/6 | Yes |

With only the first two checks, a single edit passed. The
result still missed directory targets for tests and benchmarks.
Adding the directory check exposed different failures on the
two individual edits. Only their combination worked. A later
request on the same input after a restart still asked about
the variable. Passing checks had granted no lasting permission.

This was a known bug with an instructor-written suite. The
graph learned a proposed operation from the partial change.
It needed sufficiently specific tests to establish its scope.

## Try a checked group

Use an isolated repository and trusted local Python tests.
The [runner](ocelot-select-by-checks.md#try-a-trusted-suite)
executes code in disposable copies on Linux. It tries up to
ten possible sites and at most 45 pairs. A tie among the
smallest passing alternatives gives no patch.

In a temporary checkout, commit the two removed lines in
`show.py`. Make the two replacements in the working tree.

```diff
-def a(x, y): return scale(2) + 5 + x + y
-def b(x, y, z): return scale(2) + 5 + x + y + z
+def a(x, y): return scale(5) + x + y
+def b(x, y, z): return scale(5) + x + y + z
```

In `bills.py` put three possible uses of the same operation.

```python
def scale(n): return n * 3
def retail(n): return scale(2) + n + 10
def existing(n): return scale(2) + n + 15
def wholesale(n): return scale(2) + n + 7 + 8
```

Keep the test file `test_bills.py` in a separate directory
`work` outside that checkout.

```python
import unittest, bills

class Prices(unittest.TestCase):
    def test_retail(self): self.assertEqual(bills.retail(4), 22)
    def test_existing(self): self.assertEqual(bills.existing(4), 25)
    def test_wholesale(self): self.assertEqual(bills.wholesale(4), 27)
```

From the Ocelot checkout, set `repo` to the temporary checkout
and `work` to the test directory.

```bash
run=(python -m scripts.ocelot_code --root "$repo" --within)
lesson=$("${run[@]}" --file show.py --learn-edits --save-session "$work/state" --json |
    python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])')
"${run[@]}" --load-session "$work/state" --recall-edits "$lesson" \
  --file bills.py --test-edits "$work/test_bills.py" --explain
```

Expect a preview changing only `retail` and `wholesale`. The graph
tries three sites and three pairs. The working file stays unchanged.
