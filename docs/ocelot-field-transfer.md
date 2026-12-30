# Can a learned field edit transfer across projects?

30 December 2026. Freeze graph and adapters at `1bcc96a1`. The
[first two-word exercise](ocelot-locating-words.md) used one
inspected file and two deliberately damaged helpers. Try other
modules and keep the original tests unchanged.

[MuBench](https://2024.issta.org/details/issta-2024-papers/36/Benchmarking-Automated-Program-Repair-An-Extensive-Study-on-Both-Real-World-and-Arti)
compares artificial faults with real repairs.
[Mutation-guided diagnosis of regression suites](https://arxiv.org/abs/2604.01518)
uses program variants to probe the checks themselves. For this
experiment we can tell whether the tests detected the mistake,
then whether a proposed repair actually restored the code. Neither
measure tells us how often Ocelot completes an independent ticket.

## Before scoring

Select one production module with a small focused suite per sibling.
The choices reflect suite names, imports and aggregate counts of
indexed and attribute reads. The instructor has already seen work in
these projects. Freeze the sample before measuring the mutations or
using the learner on them.

| Project | Revision | Module | Test |
| --- | --- | --- | --- |
| ozma | `da1aafca` | `controller/display_ir.py` | `test_display_ir.py` |
| ozmaos | `79a23f6c` | `scripts/validate-build-family-matrix.py` | `test_validate_build_family_matrix.py` |
| ozma-sdk | `f2a1d561` | `python/ozma_sdk/ozmapack_layout_comparison.py` | `test_ozmapack_layout_comparison.py` |
| ozmastudio | `ad76155c` | `tools/endurance_report.py` | `test_endurance_report.py` |
| ozagia | `1b954697` | `src/ozagia/eval/compare.py` | `test_eval_compare.py` |

```mermaid
flowchart LR
 A[Five modules] --> B[Freeze up to four single mistakes per module]
 B --> C[Restore the lesson in a fresh session]
 C --> D[Supply the file, receiver, operation and tests]
 D --> E[Ask for both field names]
 C --> F[Repeat with the incorrect name provided]
 C --> G[Repeat the two gaps on the correct file]
 E --> H[Record first responses and costs]
 F --> H
 G --> H
 H --> I[Compare with the original bytes and tests]
```

* Take simple Python reads `obj["key"]` and `obj.field` with a named
  receiver, a plain identifier and single-line spelling. Exclude
  calls through the read, writes and dunder names. Require two to
  five distinct names on the receiver with that kind of access.
  The correct name must be used at least twice. Substitute a
  different name seen there. Leave a correct use for the learner.
* Order possible mistakes by the SHA-256 of the commit, path, source
  line, byte column and substitute spelling, separated by spaces.
  Keep the first per kind, receiver and original word. Take the
  first four per module. Retain all of these, including undetected
  mistakes, unsupported examples and refusals.
* Teach the two forms on unrelated tiny examples with `--unit auto`.
  Use the same saved lessons across projects. Supply the complete
  module, name of the object, taught phrase and project test file.
  Withhold addresses and correct names. Record the words, selected
  lines, original outcomes, proposed digest, actual suite runs and
  whether there is any patch. No manual corrections or weak-test
  exclusions. Repeat independently with the incorrect word supplied.
* Run only inspected project code in disposable copies. Permit the
  original file and ordinary single and paired field substitutions
  on the supplied receiver. Count any attempt to go outside those
  limits as a refusal. Cap each request at 256 test runs. Preserve
  timeouts and errors. A changed file must equal the original bytes
  to earn credit. Check for a second edit on the original as a
  separate control. Do not alter the learner in response to results
  until the entire first set has been saved.

## First comparison

The [first responses](../evaluation/reports/ocelot_native_20261229/field-transfer/first)
give **zero exact patches out of 18** from the two gaps. All 18
were withheld. With the incorrect name supplied, three of the ten
mistakes detected by the tests had an exact patch. The other
fifteen requests had no patch. The graph had no access to the
chosen mistake or the original bytes.

| Module | Mistakes | Detected | Two gaps, exact | Input supplied, exact | Runs for two gaps | Runs with input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ozma display | 4 | 1 | 0 | 0 | 8 | 12 |
| OzmaOS build family | 3 | 2 | 0 | 2 | 6 | 114 |
| SDK layout comparison | 4 | 3 | 0 | 1 | 4 | 36 |
| Studio endurance | 3 | 3 | 0 | 0 | 0 | 0 |
| Ozagia comparison | 4 | 1 | 0 | 0 | 4 | 14 |
| Total | 18 | 10 | 0 | 3 | 22 | 176 |

These counts cover requests. The thirteen controls on the original
files cost sixteen runs and proposed no patches. Grading used another
eighteen runs on damaged files and ten clean baseline runs. All 56
original tests passed with and without tracing.

Of the ten detected mistakes, four had several input words consistent
with every failing test. Of the remaining six, three exceeded the
word limit and the three Studio mistakes had no eligible word.
Both teaching demonstrations used double quotes. Using single
quotes for the second example sufficed to handle either spelling
in a separate small exercise. See the [follow-up](ocelot-testing-ambiguous-words.md)
for the comparison on the exposed modules.

The two changed examples on Ozma line 463 both passed. So did a
wrong version field in the OzmaOS file. Results from the supplied
checks alone would have missed all three. Keep the distinction between
a test passing and the requested code being restored.

## Repeat a run

Use the [history exercise environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The [driver](../evaluation/repository_coding/field_transfer.py)
reads Git objects from five checkouts. The SDK must also contain
`549db9be` for Ozma's display schemas. No sibling needs to switch
branches. Omit `--check` to see the sample without running project
code. Run only suites you trust. The driver copies files into
temporary directories and runs tests on the host.

From the Ocelot project root with sibling clones one directory up,
choose a revision and flags from the table. Use a clean checkout
with an available current engine. The following runs the first
comparison in an additional worktree. It reuses the existing
engine from the original checkout if the engine sources agree.

```bash
set -eu
git diff --exit-code --quiet 16f36d13 -- runners/dsl
engine="$PWD/runners/dsl/python"
siblings=$(cd .. && pwd)
out=$(mktemp -d)
git worktree add --detach "$out/ocelot" 16f36d13
(
    cd "$out/ocelot" || exit 1
    export PYTHONPATH="$PWD:$engine:$siblings/ozagia/src"
    python -m evaluation.repository_coding.field_transfer "$siblings" "$out/first" --check
)
diff -r evaluation/reports/ocelot_native_20261229/field-transfer/first "$out/first"
git worktree remove "$out/ocelot"
```

| Saved run | Revision | Extra flags |
| --- | --- | --- |
| first | `16f36d13` | none |
| contrast | `16f36d13` | `--vary-quotes` |
| budget | `999a84ec` | `--trial-budget 256` |
| both | `999a84ec` | `--trial-budget 256 --vary-quotes` |
| quoted | `18016bbd` | Same as both. Repeat separately with `--project ozmastudio` and `--project ozma`. |
| scoped | `b1e64240` | `--trial-budget 256 --vary-quotes` |
| context | `d7f6da1d` | `--trial-budget 256 --vary-quotes --same-context` |
| attributes | `103afef5` | `--trial-budget 256 --vary-quotes --same-context` |
| unnamed | `836a78df` | `--trial-budget 256 --vary-quotes --same-context --omit-receiver` |

Use a new output directory for each condition. See the
[results and costs](ocelot-testing-ambiguous-words.md#four-runs-on-the-same-18-mistakes)
before choosing a budget. The [context comparison](ocelot-words-in-context.md#results)
measures the extra work from admitting more cases. The [last run](ocelot-locating-the-object.md#results)
also withholds the object name. The [history comparison](ocelot-field-history.md)
switches to real changes and supplies all the words.
