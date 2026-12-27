# Do checked repairs reach another file?

27 December 2026. Freeze the editor at `b8b6038f`. The
[first sibling study](ocelot-sibling-repairs.md#first-answers)
admitted eight changes. Three of them were in the same OzmaOS
validator. The other edits taught the editor to share methods and
improve reports. This time compare the existing repair modes on
a separate set of commits before changing any editor code.

## Design

[Vergopoulos, Mueller and Vechev](https://proceedings.mlr.press/v267/vergopoulos25a.html)
discuss how repository selection can distort a coding benchmark.
Track performance on a familiar path separately. A different path
can still share code or history with development tasks.
[Probe to Generate](https://arxiv.org/abs/2604.01518) uses program
variants to reveal behaviors missed by tests. On the
[inspected SDK example](ocelot-method-extraction.md#can-a-smaller-request-specify-the-same-job)
two omissions passed both upstream checks. Require an applied,
byte-identical production edit for automatic credit here. Count
different passing edits and requests for clarification separately.

```mermaid
flowchart TD
  A[Pin editor and predecessor selection] --> B[Continue the two nonempty histories]
  B --> C[Classify by earlier path and verify the environment]
  C --> D[Seal first answers under all three conditions]
  D --> E[Apply stored diffs and rerun the updated tests]
  E --> F[Report familiar and other files separately]
  F --> G[Study one failure shared by multiple examples]
  G --> H[Verify on previous tasks and altered inputs]
```

* Only Ozagia and OzmaOS had untried candidates. They had 48 and
  24 before further exclusions. We saw the counts and names of
  candidate files before selecting the scope. Use the explicit
  [file list](../evaluation/repository_coding/transfer/next_files.py)
  covering ordinary evaluation, outcomes, indexing, intent, display
  and report validation. Retain the earlier domain exclusions.
  No individual task receives a manual inclusion after qualification.
* Keep the earlier first-parent order and eligibility rules. Start
  after the last admitted candidate in each project. Exclude revisions
  already named in the coding material through the pinned editor.
  Require a failing updated check and a passing control, repeat the
  observation with tracing and verify the inventory with the reference
  production file alone. Count unavailable setups separately.
* For each project take up to three more changes on previously
  admitted paths and up to four changes on other paths. Admit each
  other path at most once. Keep the original order and vacant slots.
  These groups describe overlap with the eight earlier cases. This
  historical comparison makes no claim of unseen repositories.
* Run the commit subject alone, then with outcomes and traces from the
  complete relevant test files, then with explicit access to literal
  records in those files. The last mode searches only for record
  repairs. Every mode gets the same parent corpus. The budget remains
  32 trials and 300 seconds per request. No supplied implementation
  filename, examples, selection of test methods, answers to questions
  or manual retry of a failed request. Retain timeouts and errors.
* Save all answers before looking at selected production patches.
  Apply each proposed diff in a temporary checkout and compare with
  the pinned production file. Report agreement, passing tests,
  trial count and top-ten file selection. Count a task once per
  condition. No credit for a change to a different file. No estimate
  of developer time or full-commit completion. Later changes to the
  editor can use these cases for development, with separate results.

## First answers

The [selection](../evaluation/reports/ocelot_transfer_20261227/other-files/selection.json)
left 20 Ozagia and 19 OzmaOS candidates. Nineteen setups were
unavailable. Three reference edits failed to produce a complete
passing inventory. Two cases reused another new path and seven
exceeded a cap. Eight remained. Five commits also changed files
outside this task. Their updated suites started with 31 failures
and 137 passes.

| Paths | Tasks | Checks | Initially failing | Subject in top ten | With tests in top ten | Trials with tests | Exact changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier validator | 3 | 80 | 14 | 3 | 3 | 93 | 0 |
| Other files | 5 | 88 | 17 | 3 | 5 | 124 | 0 |

All 24 [first answers](../evaluation/reports/ocelot_transfer_20261227/other-files/first.json)
requested clarification. The record-only mode ranked all eight
targets in the top ten but proposed no trials. In ordinary repair
150 candidates broke a passing check and 67 left failures. The
[assessment](../evaluation/reports/ocelot_transfer_20261227/other-files/grade.json)
shows that even when the right file was among the suggestions the
editor failed to produce a usable change.

Two misses illustrate different limits of editing a single executed
statement. One failure reported three unequal line lengths for a
constant loaded before the test began. Another concerned a whole
family of pattern checks including an unexecuted caller. The next
experiment targets these cases with a measured diagnostic or an
explicit scope in the subject. These examples have now been inspected.

## Checked repairs after inspection

For two Ozagia tasks we developed new operations using the source,
the failing observations and the historical patch. The only prose
input to each replay was the original subject. Both used the original
import root and the complete updated test file. Neither received
test source as example records. The cases below are development
measurements. They leave the [first answers](#first-answers) unchanged.

| Task | Parent files | Subject bytes | Subject alone | Upstream fixed / preserved | Extra fixed / preserved |
| --- | ---: | ---: | --- | ---: | ---: |
| Align the terminal header, `ba3fe8d9` | 1,071 | 61 | Asked for evidence | 1 / 11 | 1 / 5 |
| Match identifiers in full, `07833689` | 1,256 | 103 | Exact preview | 1 / 29 | 4 / 4 |

Both proposed production files matched the reference bytes. In each
case the candidate and confirmation ran every upstream check. The
[replay](../evaluation/repository_coding/transfer/boundary_checks.py)
also applies each diff, verifies the saved proposal in a new process
and reruns it with additional tests. The extra checks use the same
project and fixtures and were written after inspection. Their inputs
were absent during search. See [the results](../evaluation/reports/ocelot_transfer_20261227/other-files/boundaries.json)
and [reproduction steps](../evaluation/repository_coding/transfer/README.md#recheck-scoped-edits).

### What if the failing check misses a caller?

In Python, [the dollar anchor](https://docs.python.org/3/library/re.html#regular-expression-syntax)
can match just before a final newline.
[Pattern.fullmatch](https://docs.python.org/3/library/re.html#re.Pattern.fullmatch)
requires the whole string. The request identified the module
and the family of identifier patterns. Ocelot changed four method
names using three compiled expressions. The failing check reached
lines 81, 123 and 163. The second caller of the test identifier
pattern at line 526 was outside that execution.

We removed one substitution at a time. With line 526 unchanged, all
30 upstream checks still passed. A separate test caught the dispatch
error. Each of the other omissions failed one upstream check and
one distinct extra test. Positive examples include a declared check
and a test selector with brackets.

### What if the value was loaded before tracing?

The header failure reported lengths 47, 46 and 46. Ocelot matched
the test name and the requested words to `COMBINED_HEADER`, confirmed
all three Python lengths in source and removed one trailing space.
The graph records the diagnostic hash and the row number. Failing
execution and frame counts at the declaration are both zero.

Padding the two shorter rows to 47 passed all 12 upstream checks
but chose the text fallback on a 46-column terminal. Removing the
first space instead of the last also passed the upstream tests and
lost the intended indentation. Each mistake failed a separate added
check. These checks concern Python string length. Display width
for varying fonts and terminal emulators remains unmeasured.

### Try the two examples

From the Ocelot root, use a built editor and the local test setup in
[the pytest guide](ocelot-coding-ability.md#run-a-pytest-file).
Review the parent and tests in the adjacent trusted checkout first.
The historical comparisons allowed 32 trials. The commands below
use two and produced the same diffs.

```bash
for change in ba3fe8d9 07833689; do
  case "$change" in
    ba3fe8d9) tests=tests/test_terminal_logo.py ;;
    07833689) tests=tests/test_instruction_map.py ;;
  esac
  python scripts/ocelot_code.py --root ../ozagia \
    --revision "$(git -C ../ozagia rev-parse "$change^")" \
    --ticket "$(git -C ../ozagia log -1 --format=%s "$change")" \
    --repair --python-root src --tests-at "$change" --repair-pytest "$tests" \
    --trial-budget 2 --explain --json
done
```

Read the explanation on standard error. The first run should name
the reported lengths. The second should name all four callers and
identify the one outside the failing trace. The commands leave the
sibling working tree alone.

## When one failure masks another

In the inspected OzmaOS task `ccbbaa62` the first failing comparison
stops the report reader before it checks the rest of the data.
In an offline diagnostic we applied the three historical changes
in source order. The number of failing checks fell from 12 to 11
to 1 to 0. Each intermediate report put a different check at the
top of the stack. This diagnostic used the historical answer.

[ITER](https://arxiv.org/abs/2304.12015) repeats fault localization
on partial patches. [SiblingRepair](https://arxiv.org/abs/2605.06209)
looks for related sites when several code locations need similar
changes. The latter idea fits the earlier pattern example. Here
the three comparisons use different syntax and each new failure
provides direct evidence. Try repeated localization with the same
trusted suite. Keep syntax and behavioral checks separate, as in
[MultiFixer](https://arxiv.org/abs/2607.26591). The papers use
learned models. These are design ideas for the native editor.

### Plan for the report reader

```mermaid
flowchart TD
    A[Freeze current editor and limits] --> B[Read agreed literal values in trusted records]
    B --> C[Bind a single failed comparison]
    C --> D[Run the whole suite on the cumulative patch]
    D --> E{Every prior pass preserved and a new pass gained?}
    E -->|No| F[Withhold the patch]
    E -->|Yes| G{Any checks still failing?}
    G -->|Yes| H[Find a new comparison from the latest trace]
    H --> C
    G -->|No| I[Run the full suite again before release]
    I --> J[Verify after restart with independent input variations]
```

* Freeze the starting editor at `97e91818`. Use the original
  [eight cases](../evaluation/reports/ocelot_transfer_20261227/other-files/selection.json),
  subjects, 32-trial limit and explicit `--repair-records` condition.
  Pass no patch text or additional guidance. Compare the complete
  record-mode run with the sealed results. The sample is now open.
* Limit the new operation to comparisons of literal collections or
  records in a checked Python function. Require a real rejection,
  a unique counterpart and unchanged surrounding agreements. Never
  copy an executable term or weaken the comparison itself.
* Keep a cumulative diff against the original parent. Require strict
  progress on the same named inventory, a different supported site in
  the same function, and at most four edits. Count every observation
  after the parent. Never expose a partial result as a proposal.
* Require exact production bytes on the selected task, fresh review
  after a restart and negative controls for incomplete patches.
  Test renamed shapes, conflicting records, regressions after a
  partial gain, missing evidence and insufficient budget.

### Results of repeated localization

On the [record-mode rerun](../evaluation/reports/ocelot_transfer_20261227/other-files/steps.json)
one of eight inspected tasks yielded a patch. The other seven still
asked for clarification with zero trials. For `ccbbaa62` the editor
used the original subject, 248 files from the parent, an import root
and one trusted file containing 13 tests. The reference edits from
the initial diagnostic stayed outside the request.

| Version tested | Failing call used to derive this edit | Change | Passed | Failed |
| --- | --- | --- | ---: | ---: |
| Parent | | | 1 | 12 |
| First edit | 33 | Add a missing set member | 2 | 11 |
| First two | 48 | Replace one field name and value | 12 | 1 |
| All three | 225 | Add the same member in list order | 13 | 0 |
| Confirmation | | Same production bytes | 13 | 0 |

The failing calls all led to the same local exception on line 14.
The graph tracks the caller and the comparison reached by each new
trace. The editor preserves line numbers, so it can locate the next
edit on the original text. It releases one diff. Across all eight
subsets only the complete edit passed. We reconstructed the three
intermediate or final files from the diff and verified their hashes
and pass counts against the recorded observations.

The four-trial proposal matched the historical production file and
verified after restart. The nine additional variations passed, with
eight fixes and one preserved pass. The tests include a reordered set,
a reordered list, both field names together and two different targets.
They all exercise a report reader on synthetic inputs. They establish
nothing about running the product on Windows. Under a three-trial
budget, the editor observed two partial improvements and withheld
the patch. The [replay](../evaluation/repository_coding/transfer/README.md#recheck-a-sequence-of-record-edits)
uses both the short and original budgets.

### Try the three comparisons

Review the local history and tests before execution. The parent
validator and selected test are flat Python modules in `scripts`.
Use [the file observer](ocelot-coding-ability.md#run-the-tests-in-supplied-files).
The following command reproduced the patch with four trials.

```bash
change=ccbbaa62
python scripts/ocelot_code.py --root ../ozmaos \
  --revision "$(git -C ../ozmaos rev-parse "$change^")" \
  --ticket "$(git -C ../ozmaos log -1 --format=%s "$change")" \
  --repair --python-root scripts --tests-at "$change" \
  --repair-suite scripts/test_validate_windows_native_report.py \
  --repair-records --trial-budget 4 --explain --json
```

Inspect the three steps and two incomplete observations on standard
error. On standard output check the production diff and the
`improved_twice` result. No working tree changes are needed.

## How much guidance does a wording change take?

The remaining Ozagia example, `249180a5`, changed three independent
strings. Python's [subcommand help](https://docs.python.org/3/library/argparse.html#sub-commands)
distinguishes a command's listing in its parent from the command's
own help. This program also has a standalone parser. The new upstream
test exercises the standalone route. Asking for the text it checks
leaves the other two strings unspecified.

### Experiment

This is a development task. We saw the change before writing the
[request](../evaluation/repository_coding/transfer/outcome-help.json).
The subject and the original test observations are already scored
above. Freeze the new request before implementing the operation.
On `b6cbc986` the engine found the right file among 853 through
`_add_commands`, then asked for a supported instruction. Ten files
declare both `add_parser` and `main`. One declares `_add_commands`.

```mermaid
flowchart LR
  A[Freeze request and record refusal] --> B[Bind named calls and keyword arguments]
  B --> C[Replace literal text and check the result twice]
  C --> D[Replay saved proposal against updated tests]
  C --> E[Inspect each route and omit each edit in turn]
  D --> F[Report test coverage and instruction size]
  E --> F
```

* Give the editor the parent, subject and four steps. Keep the test
  update and reference implementation out of the proposal. Supply the
  desired text, function names, callees and keywords. No source path,
  line numbers, replacement code or formatting example.
* Preserve literal meaning when wrapping at word boundaries using
  Python's [adjacent string literals](https://docs.python.org/3/reference/expressions.html#string-literal-concatenation).
  Require a unique binding and a plain literal. Keep dynamic values
  and ambiguous sites unchanged and explain why.
* Require exact production bytes, replay the saved proposal and test
  all three help surfaces separately. Compare with requests missing
  one step each. Report the number that pass only the upstream checks.
  Compare the request size with the added lines including indentation
  and line endings. Count supplied wording as part of the request.

### Results across three help surfaces

The [saved proposal](../evaluation/reports/ocelot_transfer_20261227/other-files/wording.json)
matched the production file. It changed three existing arguments and
wrapped two descriptions. Running the same instructions on the result
returned `already_satisfied`. After restarting, the reviewed proposal
fixed one upstream failure and preserved 19 passes. Five extra checks
cover the three help surfaces, available commands and an existing
action description. Three failed on the parent and all five passed
after the edit.

| Request | Upstream passed | Extra passed | Missing text |
| --- | ---: | ---: | --- |
| Full | 20/20 | 5/5 | None |
| Drop the listing | 20/20 | 4/5 | Summary in parent help |
| Drop the subcommand description | 20/20 | 4/5 | Help on the registered subcommand |
| Drop the standalone description | 19/20 | 4/5 | Help on the standalone parser |

The subject used 32 bytes. The four steps used 425 bytes, of which
232 supplied the wording. The added production lines used 349 bytes.
The request cost more bytes than the added code even before counting
the subject or JSON wrapper. Ocelot found the file, preserved the
surrounding code and formatted the change. A human supplied every
new word. This comparison does not measure development time.

### Try the wording change

With the editor built and Ozagia history available locally, run
the following preview. Lines in the explanation refer to the file
as each step read it. The first wrapped description shifts the last
keyword by one line.

```bash
change=249180a5
python scripts/ocelot_code.py --root ../ozagia \
  --revision "$(git -C ../ozagia rev-parse "$change^")" \
  --ticket "$(git -C ../ozagia log -1 --format=%s "$change")" \
  --plan evaluation/repository_coding/transfer/outcome-help.json \
  --explain --json
```

The preview needs no test inputs. [Repeat the separate
review](../evaluation/repository_coding/transfer/README.md#recheck-supplied-help-text)
to inspect the omissions and all 25 checks.
