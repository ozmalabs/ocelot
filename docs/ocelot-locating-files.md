# Can Ocelot find the file from failures?

31 December 2026. [Comparing lessons](ocelot-comparing-lessons.md)
still needed the instructor to identify the file. Given a small
package, can the graph find a single supported change across the
package? Use the same eight examples. Freeze the suite variants and
the demonstrations before testing. This remains an inspected case.

## Plan

```mermaid
flowchart LR
 A[Load the saved lessons] --> B[Reserve tests for every eligible lesson]
 B --> C[Observe all files twice]
 C --> D[Find the paths visited by every failure]
 D --> E[Read the relevant regions of those files]
 E --> F[Check a region against all failures by path and line]
 F --> G[Compare versions of the full package]
 G --> H[Withhold ambiguity or show one verified patch]
```

* Let `--compare-lessons` accept repeated paths or a tracked Python
  glob. Keep the 4 MiB limit. Bound this mode at 32 files so 128
  tests fit the existing 4096 coverage records. Never drop a matching
  file to fit. Leave earlier trial limits in place.
* Ask the graph which files need a syntax reading after two identical
  measurements. A row in another file at the same line number cannot
  substitute for a visit. Preserve the complete input set and verify
  all digests, the suite and the inventory through every trial. Check
  that the rendered version matches the version actually tested.
* Test disjoint failing paths, multiple visited files, identical line
  numbers, missing and changed measurements, reordered files and
  altered versions of a file outside the suggested edit. Remove the
  file selection rule. Check that the adapter cannot choose a file.
* Repeat the Ozma exercise on **all** Python files in the parent
  `agent/multiseat` package. Supply no diff, file label, operation,
  line or arguments. Check what the original and augmented suites
  decide. Compare the result with the earlier replay and run a test
  withheld from selection. Record the amount of instructor help and
  any refusals. Keep the scope to one edit at a time.

## Run a small example

From the checkout in the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises),
run the [standalone demonstration](../evaluation/repository_coding/package_demo.sh).

```bash
OZMA_NO_LLM=1 bash evaluation/repository_coding/package_demo.sh
```

It creates a temporary repository and keeps the teaching files, JSON
and saved sessions in the directory it prints. The only code under
test is the small example in the script. Six demonstrations teach
three changes to `record(tree, wing)` and `store(bag, box)`. A new
process then receives three files and two tests. Only the tests say
which behavior is wanted.

* The `duplicate` lesson removes a reference to a local variable.
  `different_scope` excludes it from automatic use.
* The `group` lesson wraps an argument in a tuple. It fails a check.
* The `reverse` lesson swaps two arguments. It passes, including a
  case where both arguments are the same.

Both `order.py` and `queue.py` ran during the failure. The third
file contains the very same call and was never reached. After ten
suite runs, the CLI printed `reverse add task worker` and a preview
at `app/order.py:6`. The enclosing function body starts at line 5.

```diff
-    add(task, worker)
+    add(worker, task)
```

For your own session and trusted Python unittest file, substitute
your repository, pattern and paths. You can repeat `--file` in
place of `--tracked`. The flag authorizes running those tests.

```bash
python -m scripts.ocelot_code --root example --tracked 'app/*.py' \
  --load-session taught --compare-lessons --test-edits test_order.py \
  --trial-budget 10 --explain --json
```

## Ozma results

All 23 Python files at `503508f6` participated in every check.
Each of the six failures reached 24 lines in `seat.py` and no lines
in another package file during the test call. The graph requested
syntax from that file alone. This is an easy file selection.

| Suite | Runs | Distinct passing changes | Decision |
| --- | ---: | ---: | --- |
| Original 22 | 14 | 2 | Withhold |
| With a check for an initialized event | 14 | 1 | Guard the call on line 139 |
| Same 23 with reversed input order | 14 | 1 | Same patch and observations |

A final run of all 24 checks passed, including the waiter check held
back for grading. [The measurements](../evaluation/reports/ocelot_native_20261229/package-comparison.json)
match the earlier [single-file result](ocelot-comparing-lessons.md#what-the-checks-decided).
This recovered one region of a known five-file commit. It needed the
package boundary, the eight demonstrations and a new test written
by someone familiar with the failure. The result says nothing about
discovering a specification or solving the whole commit.

Use the [same historical test environment](ocelot-local-substitutions.md#try-it)
and a fresh output path to [repeat the exercise](../evaluation/repository_coding/package_comparison.py).

```bash
OZMA_NO_LLM=1 python -m evaluation.repository_coding.package_comparison \
  ../ozma /tmp/package-comparison.json --check
```

## What protects a file outside the edit?

The [graph](../scripts/practice_comparison.py) requests readings
only from files reached by every failing test. The
[location rules](../scripts/practice_reached.py) check the path and
line together. Every original and proposed version carries the
digests of **all** files, including ones outside that reading. The
graph checks the entire set again against the rendered result.

With `WorldAdapter.compare_file_lessons` both observers take the
complete mapping from path to text. For each failed check, include
one coverage row per file. Use an empty line list for no visits.
The [package tests](../tests/test_practice_package_migrated.py)
reverse which call was visited, exercise two plausible locations,
omit a check, alter an unvisited file and remove the graph rule
for selecting files. The [isolated check](../evaluation/repository_coding/check_runtime.sh)
also runs the standalone demonstration without the separate editor,
rule generators or evaluation modules.
