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
