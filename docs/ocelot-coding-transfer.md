# Learning which repair is wanted

**Outcome, 27 December 2026.** Keep Ocelot in supervised use. Both
editors withheld all ten [fresh ticket-only changes](#results-on-the-next-ten).
With three public checks each made the same plausible one-line repair.
Neither earned automatic credit. On [previously studied changes](#results-on-exposed-tasks)
the revised editor earned credit on five of ten with checks.

For a working example, [preview the SDK and Studio plans](ocelot-coding-ability.md#preview-the-sdk-and-studio-plans),
[answer a question about a dependency cycle](ocelot-coding-ability.md#answer-the-ozagia-cycle-question)
or [select a verified expression](ocelot-coding-ability.md#try-a-verified-expression-on-another-function).
The [reproduction guide](../evaluation/repository_coding/transfer/README.md)
separates the comparisons from these instructed examples.

The [second sibling survey](ocelot-fresh-siblings.md) records 51 more
subjects and two new development examples. The guided editor can now
preserve an initial Python reading across repeated checks and restore
JavaScript preview fields while keeping later user edits.

## Decision and prior evidence

27 December 2026. Start at `705a0960`. The previous [two frozen
editors](ocelot-independent-repair.md) each solved zero of ten new
historical tickets. Four apparently useful proposals regressed existing
behavior and two more failed a different check. The later successes on
known cases are regression tests now. Leave the previous sample closed.

A developer needs an answer to a practical question. When several edits
explain the same bug, can Ocelot use a small amount of extra evidence to
resolve it, or show which input would decide between them? Keep the
original goal of five accepted first proposals on ten new requests,
no new failures, and a net human time saving. Report each separately.
A machine experiment cannot establish the last part. No unattended
writes, learning, deployment or changes to the worker are in scope.

## Research behind the design

* [Can Coding Agents Verify Their Own Diagnoses?](https://arxiv.org/abs/2612.09483)
  separates picking an informative input from interpreting the result.
  Compare actual rival patches on the same permitted inputs. Ask about
  an observed difference. A prediction cannot supply the expected value.
* [Probe to Generate](https://arxiv.org/abs/2604.01518) studies tests
  that distinguish neighboring implementations. Keep a bank of controls
  away from the initial failure. If an affordable candidate breaks one,
  carry that counterexample into the remaining search.
* A [review of evidence for patch correctness](https://arxiv.org/abs/2611.10837)
  distinguishes tests used in search from independent assessment. Keep
  input origins, exposure, verification limits, timeouts, refusals and
  wrong answers. A successful check alone earns no correctness claim.
* The [QuixBugs authors](https://github.com/jkoppel/QuixBugs) provide
  focused algorithm repairs. [More Itertools](https://github.com/more-itertools/more-itertools)
  supplies real Python maintenance changes, including test histories.
  Use these as distinct local comparisons with different sources of
  instruction. Neither represents all repository engineering.

## Execution order

```mermaid
flowchart TD
 A[Pin revisions and evaluation rules] --> B[Prepare independent inputs without opening the fixes]
 A --> C[Challenge competing repairs and ask about differing behavior]
 A --> D[Use affordable tests first and retain counterexamples]
 C --> E[Exercise saved questions and new checks on invented code]
 D --> E
 E --> F[Expand evidence for sequence and iteration repairs]
 B --> G[Freeze editor and budgets]
 F --> G
 G --> H[Seal ticket and assisted answers before grading]
 G --> I[Screen new SDK and Studio commits against their parents]
 H --> J[Assess regressions and review alternatives]
 I --> K[Reconstruct a supervised sibling change and check transfer]
 J --> L[Improve shared mechanisms and repeat known tasks]
 K --> L
 L --> M[Document limits and verify the merged revision]
```

### A and B. Freeze the source of each task

Keep upstream repositories and raw solutions outside this tree. Use local
Git objects. Only the evaluation program reads both sides for eligibility
and grading. Until first submissions are sealed, inspect the protocols,
aggregate counts and invented tests only. The editor sees the original
sources, request and explicitly exposed observations. Do not give it
Git history, test sources, a reference change or a grading result.

1. Use first-parent history through More Itertools
   `dee080e17b6f9130c3e381f49578caa258e08a36`. Require a change to
   one existing `more.py` or `recipes.py` module with 1–16 additions and
   1–16 deletions, a change to its Python tests and a real executable
   difference in the module. Order by SHA-256 of
   `ocelot-iterators-1/` followed by the full commit ID. Use the first
   ten reproducible changes with at least one parent failure and three
   parent passes, and a passing reference on the same inventory.
   Count setup exclusions. If necessary extend only the line threshold
   to 32, then 64, in separate strata. Do not replace an editor miss.
   Use the commit subject and, for a merge, the accompanying description.
   A commit description can give away the fix. Report that limitation.
2. Pin QuixBugs at `4257f44b0ff1181dedaedee6a447e133219fcebf`.
   Use the following 20 Python exercises with JSON input/output contracts.
   The set is fixed before opening program and test contents.

   ```text
   bucketsort find_first_in_sorted find_in_sorted flatten hanoi
   is_valid_parenthesization kheapsort kth lcs_length lis
   longest_common_subsequence max_sublist_sum mergesort next_palindrome next_permutation
   pascal powerset quicksort rpn_eval wrap
   ```

   Preserve upstream row order. Use the exercise name and original buggy
   code as the request. Keep all twenty in the denominator, including
   incompatible cases. These exercises measure local repair under a
   separate contract. Never add them to the count of real tasks.
3. The SDK advanced seven first-parent commits from `b30eb280` to
   `83fbca9` and Studio one from `834a5de` to `805e394`.
   The subjects and file statistics have already been inspected.
   Screen all eight subjects, including test, prose and new-file work.
   Treat a later worked example as supervised. Other sibling tips are
   unchanged. Leave the local changes in the Ozma checkout untouched.

### C through G. Build a transferable capability

* Keep planning, decisions about competing repairs, example generation
  and release in the native graph. Python supplies committed files,
  disposable execution and measurement. Use trusted local checks only.
* Offer a small example interface for ordinary functions. When a pair
  of plausible changes survives the same observations, compare them on
  explicitly authorized inputs. Require reproducibility before asking
  about a difference. Preserve unknown results and ambiguous cases.
  A supplied answer needs a fresh comparison on the original code.
* Separate a cheap search from a wider public check. Retain a failing
  counterexample during search. Every proposal must satisfy the complete
  public contract twice. Preserve the separate reviewed verification path.
* Use development cases with reversals, missing controls, renamed
  variables, nested calls, iterators and boundary values. Refuse a
  changed corpus, missing evidence, unearned certainty and excess work.
* Record exact runner options, case filters, label budgets and freeze
  revisions before evaluating new cases. Development must not depend
  on a reference diff. Do not implement handlers for benchmark names.

### H through M. Evidence and decision

Compare `705a0960` and the frozen editor with a fresh graph for each
submission. First use the request alone on the real repository.
Then expose the first failing check and at most two passing controls
per task. A broader public condition may use additional tests, reported
separately. Reserve distinct cases for final assessment. Give each
editor at most 128 revision measurements and 300 seconds per condition.
Count initial executions, rechecks, requests for more evidence and
timeouts. Do not retry or omit a wrong first answer.

Grade every proposal against the same named checks as parent and
reference. Confirm that the emitted patch applies and reproduces the
tested bytes. Review scope, behavior and disagreements with the reference.
Report test success, unresolved uncertainty and credited changes
separately. Exposed follow-ups cannot revise a first result. Recheck the
earlier supervised and Python trials and the ordinary coding suite,
then verify the published merge. Human timing still requires separate
participants under the [paired protocol](../evaluation/repository_coding/repair/README.md#measuring-developer-time).

## Freeze before first submissions

The editor is `031edfe7b469504ccbaa08b7e82999616165f5b7`. Its native source
tree is `740caa2041c129990764ad581c7a031eac04954c`. The two local debug
executables were built from the same checkout path. The SHA-256 digests
are `060fe475255c13a64d13440702bcec601a07d31daf7a239a7acd3c3eb33b9ef5`
for `705a0960` and
`90e310abf71b3ac837c605bfc21bd80c912ab8595bd1af8421ec1896ffdc5a57`
for the new one.

Preflight used Python 3.14.10 with the pinned copy of six.py. Static
discovery incorrectly tried to run methods on mixins as independent
tests. One such method ID appeared in the setup diagnostic. A second
inventory included doctests loaded from production code. Their contents
could change as a result of editing. The final inventory uses unittest
discovery on each concrete test class defined by the chosen test module.
It includes inherited methods. Selection and repeated selection produced
the same SHA-256 digest,
`49050d1cd3f5db96cf6f759de0ec635584fc20a287252c9292cd41ddfc2b324e`.
No patch or editor answer was inspected. Within the first stratum,
20 candidates yielded ten reproducible tasks and 3,521 tests. In the
separate exercises there are 141 distinct methods on 19 executable
cases. Keep the unavailable twentieth case in all scores.

The [harness](../evaluation/repository_coding/transfer) runs 206 first
attempts or explicit unavailable entries. The input conditions are fixed.

* First use commit text alone with both editors on ten library changes
  and eight sibling subjects. Only the ten library changes have the
  full independent grading protocol. That ticket condition is the
  primary measure. Report file rank separately.
* On library changes and exercises, each editor gets the first failure
  and up to two parent passes. Prefer the same class and break ties by
  method name. The exercise method order follows the JSON lines.
* For a separate wider comparison, each editor may also see the next
  two failures and three more passes. Reserve at least one distinct
  method wherever possible. Record repeated inventories. Test the
  current editor once more on exactly the wider checks with screening
  enabled. Additional parent failures cannot be deferred. Search sees
  coverage of the entire public suite. A screen can only reject.
* On exercises only, try the new example mode on the same small set of
  labels, permitting neighboring inputs for comparison. This mode calls
  a function directly and requires ordinary JSON data. The conventional
  exercise runner also materializes generators and serializes tuples as
  arrays. Keep their scores separate. No one answers a question during
  first submissions.
* Use three concurrent tasks at most. Keep 300 seconds and 128 revision
  measurements per attempt, including screens and contrast runs. Count
  method invocations separately from revision runs. No trial uses a
  previous graph. Do not interpret the measurements as human time.
* Require an applicable patch, restored parent failures, every passing
  check preserved and a surviving undisclosed method. The automatic
  count additionally requires exactly the upstream files or the same
  Python syntax excluding docstrings and formatting. List any different
  but test-passing changes separately for review. Report divergent edits,
  regressions and all withheld changes. Preserve all first attempts.

## First answers and independent review

[Inputs](../evaluation/reports/ocelot_transfer_20261227/selection.json),
[sealed digests](../evaluation/reports/ocelot_transfer_20261227/submissions.json),
[grades](../evaluation/reports/ocelot_transfer_20261227/grade.json) and
[additional checks](../evaluation/reports/ocelot_transfer_20261227/probes.json)
are separate records. Both versions gave the same first decisions on the
shared conditions. The primary goal was missed. File rank helped with
navigation. It did not translate into an accepted change.

| Request | Cases | Proposals | Passed all listed methods | Regressed | Automatic credit |
|---|---:|---:|---:|---:|---:|
| Library ticket | 10 | 0 | 0 | 0 | 0 |
| Library, small or wider checks | 10 | 2 | 2 | 0 | 0 |
| Exercise, small checks | 20 | 7 | 3 | 2 | 0 |
| Exercise, wider checks | 20 | 3 | 3 | 0 | 0 |
| Exercise, direct examples on new editor | 20 | 5 | 2 | 1 | 0 |

* The right module ranked first on nine library tickets and in the
  first ten on all ten. There were just three files per library snapshot.
  On eight sibling subjects there was one first place and two top-ten
  hits on existing files. Both editors withheld all eight changes.
* The ordinary wider and staged runs made identical proposals. Staging
  reduced labelled method calls from 1,188 to 642 on the library and
  3,193 to 2,665 on exercises. Their summed durations went from 50.5 to
  50.9 seconds and 33.7 to 36.2 seconds respectively. Starting extra
  processes has a cost. These data show no time saving.
* One exercise was unavailable at preflight. Direct examples had an
  additional incompatible floating-point case and raised no questions.
  The question mechanism has development coverage only.
* In both library proposals the editor used an optional fallback where
  the input belonged. Passing all 328 or 544 methods hid the errors.
  With a list as the fallback, the first patch returned its last item
  even on a nonempty input. The second patch failed on a reverse-only
  object and on an iterable with reverse iteration disabled. Extra tests
  gave the two patches 1/4 and 1/3, their parents 2/4 and 2/3, and the
  references 4/4 and 3/3. Both edits lose previously working behavior.
* In two exercises the remaining syntax difference was a trailing
  standalone description. Ignoring just that string shows matching
  bodies for bucket sort and Pascal's triangle. The RPN calculator
  reversed arguments in a nested helper instead of its only caller.
  It passed additional subtraction, division and nested-expression
  checks. These three are plausible on review. The automatic score
  remains zero under the original definition.

The 36 extra checks across 17 cases were written **after** seeing the
answers. All passed on the references. They demonstrate specific
mistakes and provide regression coverage. All tasks and observations
here are now development data. A future decision on independent success
requires another unseen set and separate measurements of human effort.

## K. Supervised changes from the sibling update

The original eight subjects produced no patches. After reviewing their
diffs, two new kinds of instruction were exercised against their parents.
Each plan is 554 bytes when serialized. The expected values and prose
came from the instructor. All program execution was in disposable copies.

* [SDK 83fbca94](../evaluation/reports/ocelot_transfer_20261227/sdk-test.json).
  From 982 parent sources the editor selected the test class, reused its
  setup, bound helpers and generated six assertions. The seven original
  tests passed with a deliberately wrong accounting figure. The new test
  and upstream test each rejected it. Both eight-test suites passed on
  the unchanged SDK. The generated method differs from the upstream one.
* [Studio 805e3949](../evaluation/reports/ocelot_transfer_20261227/studio.json).
  Three instructions selected the two production files out of 138
  sources, including HTML. Both resulting files matched upstream bytes.
  The evaluator supplied the upstream browser test. It failed on the
  parent and passed on the proposal and reference, including 1440 and
  390 pixel layouts. Two Firefox runs agreed. Node reported 141 passes,
  zero failures and five skips.
* Both plans made no changes when repeated. Each withheld its patch on
  six missing, stale or conflicting inputs. The full comparisons retain
  their original corpus without HTML to preserve editor parity. Neither
  result establishes performance on an unseen issue or a time saving.

## L. Evidence reuse and final check declared before selection

The [RETRACE authors](https://arxiv.org/abs/2610.04658) distinguish a
repair associated with a particular failure from all the changes in a
commit. [Learning to Commit](https://arxiv.org/abs/2603.26664) looks at
conventions from repository history. Use one reviewed, executed result
as a source of a *hypothesis*. Generalize a small expression over its
parameter roles. Keep the originating request, proposal, comparison
and new measurements separate. Require explicit selection of a trusted
saved request, matching syntax in a failing execution, a passing control
and fresh confirmation. A summary reported by the caller cannot supply
the execution record. Check renamed inputs, conflicting evidence, a
changed pattern, a misleading near match and a task with a different
answer. This is a supervised transfer experiment.

For a final check without saved examples, freeze the ordinary editor
before any further selection. Compare it to `031edfe7` on **exactly the
next ten** eligible More Itertools changes in the existing order. Exclude
the entire first inventory, including preflight exclusions. Use the same
tiers, eligibility, ticket, first failing method, two public control passes,
hidden controls, time limits and automatic credit rule. Seal all ticket
and small-check attempts before grading. Leave these inputs closed to
further development in this milestone. There is no claim of independence
between histories of the same project. Changes can involve the same
functions or even be visible in another revision. Keep the three previous
samples, this final comparison and the supervised results separate. A
review of developer effort remains necessary.

### Frozen editors for the next ten

Use these two builds for four conditions on the new input set. Each
condition gets 128 trials and 300 seconds per case. Start from scratch
without prior questions, expressions, extended controls or user examples.

| Role | Revision | SHA-256 of local debug binary |
| --- | --- | --- |
| First library editor | `031edfe7b469504ccbaa08b7e82999616165f5b7` | `90e310abf71b3ac837c605bfc21bd80c912ab8595bd1af8421ec1896ffdc5a57` |
| Revised editor | `a3572c9c61097a7f7fe6fff59c9b922db9c798de` | `53015b86e5d5a8bb5b28fd221e2e56ededf9f358c43e1e6b7029e0ae4af9b462` |

[Follow-up protocol](../evaluation/repository_coding/transfer/followup.py)
checks that the original twenty preflighted commits form a complete
prefix of the order. Pin the next selection after two matching
preflights. Seal both editors on subjects alone, followed by both with
the same three methods exposed. Publish the hashes and scores, keeping
the private responses and sources local.

## Results on exposed tasks

The [repeat of the original comparison](../evaluation/reports/ocelot_transfer_20261227/development)
used `a3572c9c` after development. This editor checks which expression
supplies a result, which one is a fallback, and whether an iteration
or duration change requires another matching use in the same function.
It can also use a diagnosed failure to test a small alternative at a
particular site. The implementation and the input examples both reflect
the first review.

| Known library cases | Proposed | All listed checks passed | Automatic credit | New failures in listed checks |
| --- | ---: | ---: | ---: | ---: |
| Ticket | 3/10 | 3 | 2 | 0 |
| Three public methods | 7/10 | 7 | 5 | 0 |
| Wider public methods | 7/10 | 7 | 5 | 0 |
| Staged methods | 7/10 | 7 | 5 | 0 |

The seven assisted patches also passed the 17 extra checks associated
with those cases. Three matched exactly and two had equivalent syntax.
Two had different syntax. The editor withheld the earlier incorrect
change in `de5ba0e9` and replaced the other incorrect one in `7de169f7`.
On the exercises the small suite still admitted two regressions. The
wider suite avoided them. The same eight sibling subjects still produced
no changes. The earlier Django development results remained 8/20 with
tickets and 13/20 with checks. Never combine these counts with fresh
tasks.

The [saved repair experiment](ocelot-coding-ability.md#try-a-verified-expression-on-another-function)
uses a separately measured result from a trusted session. A two-argument
rounding rule transferred to a function with different names. On another
task its first prediction was wrong, the tests rejected it and the search
found a remainder operation. In [restart and conflict tests](../tests/test_repository_repair_transfer.py)
an unverified follow-up could not serve as an example, and a later
regression blocked reuse. The current rule accepts a small set of
single-return Python expressions. Every parameter must participate,
in the same positions. These are constructed examples. No historical
comparison used this option.

## Results on the next ten

The [selection](../evaluation/reports/ocelot_transfer_20261227/holdout/selection.json)
used 32 further candidates. Eleven failed on the reference, five lacked a
parent failure, two had no executable change and four failed preflight.
Three preparations agreed on all inclusions, exclusions, exposed checks
and measured results. The middle run reported a setup exception for
one excluded revision that failed the reference in the other two runs.
The first and third records were byte-identical and fixed before
[submission](../evaluation/reports/ocelot_transfer_20261227/holdout/submissions.json).

Across the ten cases there were 4,698 method results per full pass,
12 failing on the parents. All reference checks passed. Both editors
ranked the relevant module first ten times in a set of three sources.
The two [gradings](../evaluation/reports/ocelot_transfer_20261227/holdout/grade.json)
matched byte for byte.

| Editor and input | Proposed | Passed full inventory | Lost existing passes | Automatic credit |
| --- | ---: | ---: | ---: | ---: |
| First editor, ticket | 0/10 | 0 | 0 | 0 |
| Revised editor, ticket | 0/10 | 0 | 0 | 0 |
| First editor, three public methods | 1/10 | 1 | 0 | 0 |
| Revised editor, three public methods | 1/10 | 1 | 0 | 0 |

Both editors made the same one-line change in `product_index` on
`5a1d64d1`. Each used the materialized tuple for the length of the element
and kept the count of input arguments on the other side. Upstream used
the count of materialized pools there. For ordinary iterables there is one
pool per argument. The proposed patch passed all 555 methods, including
552 outside the public checks. It also passed [seven later checks](../evaluation/reports/ocelot_transfer_20261227/holdout/probes.json)
including all 121 positions for zero through four three-choice pools.
The parent passed one of seven and the reference passed seven. A
deliberately malformed pool whose `__iter__` raises `StopIteration` can
truncate the materialized pools. The reference then accepted a shorter
element that the candidate rejected. The patch looks useful for the
ordinary contract. The automatic count remains zero.

**Decision.** The revised editor produced more usable proposals on
known tasks. On fresh tasks the original editor already made the one
plausible repair. There is no measured gain in independent repairs, no
evidence of five accepted first answers in ten, and no estimate of
developer time saved. Preserve this comparison as recorded. Do not
count a later replay of either library sample as new work.

## M. Check whether the instructions affect the result

Before closing the supervised work, check how much of the apparent
success depends on the instructor and how much of the resulting code
is exercised. Keep both editors frozen. Use only the known SDK and
Studio examples. Test each of the six SDK expectations with one
incorrect value at a time and require a failure of the new method
alone. In Studio withdraw the workspace text, caption, description
link, help, failure feedback and success feedback separately.
Measure the visible effects on a real page, including a camera that
cannot be saved, a successful addition and a duplicate name.
Keep negative controls, proposal hashes and outcomes. These are
diagnostic tests written with knowledge of the requested effects.

[Two runs](../evaluation/reports/ocelot_transfer_20261227/effects.json)
produced the same record. On the SDK the original proposal passed all
eight tests. Each of six single-value changes produced a different patch.
The generated method alone failed in every case. The editor faithfully
encodes an instructor's incorrect expectation too. The measurements
establish that the expectations are exercised, while the original
incorrect accounting example establishes the value of one expectation.

In Firefox at 1,440 pixels the parent had none of the six effects and
the full proposal had all six. Withdrawing one at a time lost exactly
that observation. The failure-path check temporarily set the camera
zoom to an invalid number. The draft survived, no scene appeared and
the camera was restored before the next paint. A successful keyboard
action then created one scene and cleared the input. A duplicate click
left one scene. No test triggered a download. These extra controls are
separate from the upstream two-layout workflow.

## Where a saved expression helps

The [alignment experiment](../evaluation/repository_coding/transfer/alignment.py)
places a known error in two different copies of a helper that already
works in the SDK and Ozagia. Nothing was changed in either checkout.
Each trial uses just the Python module, read from its pinned commit
with its original relative path. This removes the need for file discovery.
One instructor supplies the whole correction to the SDK copy in 89 bytes,
then checks one failing and two passing examples. A fresh session grew
from 1,195 to 5,162 bytes after the request, proposal and verification.
This includes evidence and bookkeeping as well as the expression.

Ocelot reopens that checkpoint for each Ozagia trial. The same 59-byte
request and three examples are supplied with or without the ID of the
verified request. The second pair also renames both parameters. **These
are two variations of one shared formula.** The [results](../evaluation/reports/ocelot_transfer_20261227/alignment.json)
matched on two runs.

| Target | Without a selected example | With the verified example | Additional check |
| --- | --- | --- | --- |
| Shared helper | Withheld after 11 trials | Exact restoration in 2 trials | 130/130 |
| Renamed parameters | Withheld after 11 trials | Exact restoration in 2 trials | 130/130 |

For each permitted alignment the new check verifies divisibility and
the interval from the requested size up to the next block. It includes
sizes above the exact integer range of a double. A separate previously
passing boundary also had to survive. These measurements concern an
injected error on a known pair. They do not establish autonomous recall,
performance on new tickets or the human cost of supplying examples.

### A check on how often the expression shape occurs

A Python syntax scan of the five remote tips counted ordinary function
definitions, including methods and nested definitions. It excluded paths
matching the [published filter](../evaluation/repository_coding/transfer/alignment.py)
including fixtures, test, benchmark, example, vendor and sensitive paths.
No module was executed during this scan. The tips are in the record.
Ozma used `origin/main` at `c10d1d44`. The divergent local branch and its
uncommitted lockfile stayed untouched.

| Project | Python files | Definitions | Simple returns | Operators and parameters only | Small constants | Plain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OzmaOS | 95 | 614 | 52 | 1 | 0 | 0 |
| SDK | 352 | 2,767 | 208 | 2 | 2 | 1 |
| Ozma | 626 | 8,506 | 335 | 5 | 4 | 0 |
| Studio | 16 | 107 | 5 | 0 | 0 | 0 |
| Ozagia | 960 | 16,165 | 1,319 | 5 | 4 | 1 |
| Total | 2,049 | 28,159 | 1,919 | 13 | 10 | 2 |

The columns narrow from a single return with one to six simple parameters
and an optional docstring, to permitted operators or names using all the
parameters, to a limited set of literals. The last column also removes
docstrings and parameter annotations. This is a rough count of possible
shapes before matching a verified source or observing a failure. It does
not estimate how many actual changes are repairable. The two plain
definitions are copies of the alignment helper.

## Additional supervised check after the frozen comparison

The scan shows how restrictive the first version of selected reuse is.
Keep the library comparison closed. Do not revise its grade, inspect
more cases or use those cases as development data. Test a separate
change to the optional `--repair-from` path. Use `a3572c9c` as the frozen
baseline and keep ordinary candidate generation unchanged.

* Support a leading plain docstring, comments and simple explicit
  scalar annotations. Preserve their source. Reject contradictory
  types on a saved and a new signature. Require the complete expression
  to use all parameters in order of declaration as before. Preserve
  earlier saved examples without type metadata.
* Check a limited validation prefix with a direct raise. Do not allow a
  conditional assignment, parameter rebinding, another successful
  return, a dynamic string expression or a default value to stand in for
  a declaration. Match the exact statement reached by a failing test and
  a previously passing control. Require fresh execution and confirmation.
* Compare the old and new paths on two **known** definitions read from
  the same pins. Extract only the top-level function to isolate package
  dependencies. The source is deliberately changed in memory. For
  `application_parts` in the SDK use ordinary division rounded down in
  place of rounding up. For `audio_bandwidth_uncompressed` in Ozma replace
  the final multiplication by addition. Supply each formula in an
  earlier, independently checked simple example with different names.
  Run ordinary search and selected reuse on the same examples. Keep
  ordinary successes and test any proposal on a separate input grid.
* These are measured examples of instruction following. Neither
  definition had a reported defect. No outcome here counts as an
  unassisted ticket or an independent discovery.

### Additional measurements

Compare the [frozen result](../evaluation/reports/ocelot_transfer_20261227/documented-before.json)
to [the selected reuse extension at `adde9adf`](../evaluation/reports/ocelot_transfer_20261227/documented-after.json).
Two executions of each gave identical records. Each test supplied the
correct formula in an earlier example with different parameter names.
The control attempt reopened the same verified lesson without selecting
its request. A trial measures one candidate or confirmation.

| Mutation | Ordinary search, both builds | Selected, frozen | Selected, extension | Independent checks |
| --- | --- | --- | --- | --- |
| SDK split count | Withheld after 6 | Withheld after 6 | Restored in 2 | 84 sizes and widths |
| Ozma audio bandwidth | Restored in 5 | Restored in 5 | Restored in 2 | 36 rates, channel counts and depths |

The successful returns exactly matched the original functions, including
their docstrings and declarations. The bandwidth formula was already
within ordinary search. Selecting an example affected the number of
trials on this case. These are isolated functions with deliberate errors.
The full SDK and Ozma packages were never loaded by this comparison.
A separate check loaded an untyped checkpoint created with `a3572c9c` and
applied it to both plain and documented code. A disagreement in explicit
scalar types excluded the saved candidate. The ordinary edits still had
to pass their own tests. The 40 frozen library submissions remain closed.


## Validation on exposed work

The [validation record](../evaluation/reports/ocelot_transfer_20261227/validation.json)
compares twelve reruns with their original records. They used the native
editor at `adde9adf`. The code in `runners/coding` was the same for all
twelve. Neither of the two library comparisons was rescored.

* The twenty Django tasks kept the same decisions, patches, trial
  counts and test results. The number of alternatives generated changed
  for ten assisted tasks. The record lists every difference.
* The supervised SDK, Studio and alignment outcomes matched. Adding HTML
  to interactive snapshots increased the SDK test inventory from 982 to
  986 files. Both CLI previews produced the tested patches.
* Both groups of five earlier guided changes and their renamed versions
  reproduced their outcomes. The goal, guard and lesson comparisons also
  matched. Checkpoint sizes changed. A first run of the second group
  stopped during heavy disk activity. The discovery test timed out and
  the traversal control produced no results. The repeat used the original
  time limits and finished.
* In a separate [guide check](ocelot-coding-ability.md#verify-a-reviewed-proposal-with-examples)
  at `95bce92b`, a reviewer gave three JSON examples after the proposal.
  The verifier recorded one fix and two preserved passes. On a second
  repository, the chosen expression passed the new checks twice.
  A [regression test](../tests/test_repository_repair_transfer.py)
  records a contradictory case in another review and verifies that the
  expression is then unavailable for reuse.

The [comparison command](../evaluation/repository_coding/transfer/README.md#compare-an-exposed-rerun)
checks the original file hash and the fields used to judge repeatability.
Changes in build identifiers, raw response hashes and running times are
reported separately or omitted. None of these repetitions earns new
first-answer credit.


## Run repairs inside a package directory

At `87826468` a reviewed proposal accepts `--python-root`. Search still
uses the repository root for imports. On SDK `83fbca94` and Ozagia
`bf25ddf6` the public names for the alignment helper were rejected by
the example reader. An external unittest using the same imports could
not load its methods. Selecting just `python/` or `src/` and stripping
that prefix in an experimental harness was enough to run the checks.

Extend the option to repair search. Keep all Git paths and source pins
in the editor, restrict execution and changes to the named import root,
and distinguish identically named modules at different roots. Bind
reopened example questions to the original import location. Keep
unscoped requests and historical checks unchanged.

Repeat the [alignment control](#where-a-saved-expression-helps) with
all 986 eligible SDK files and all 1,992 eligible Ozagia files, including
HTML. Introduce the same single rounding error in memory. Use the whole
SDK correction as the demonstration. Verify it with new JSON labels.
Try the Ozagia task with and without selecting that stored correction
after a restart. Compare public examples against named Python tests,
require patches against original Git paths, then use the separate 130
boundary checks and one control. Include a no-error case on real Git
commits. These are known controls for transport and transfer. All original
implementations already work.

### Package results

Two runs produced identical [records](../evaluation/reports/ocelot_transfer_20261227/packages.json).
Both unmodified commits stopped before a trial. The SDK example restored
the file exactly, fixed the partial allocation and preserved two controls.
The observer staged 812 eligible Ozagia files from `src` as its Python
source set. The SDK had 284 under `python`. The remaining files still
contributed to each snapshot digest.

| Ozagia evidence | Ordinary search | With the verified SDK example |
| --- | --- | --- |
| Three JSON examples | Withheld after 11 trials | Exact restoration in 2 |
| Three unittest methods | Withheld after 11 trials | Exact restoration in 2 |

Both proposed patches used the original Git path and matched each other.
Both passed the 130 boundary cases and preserved the other method. The
two interfaces express the same three examples on one shared helper.
This checks package loading and selected reuse after a restart. It adds
no independent ticket successes. [Reproduce the package replay](../evaluation/repository_coding/transfer/README.md#repeat-with-the-normal-package-imports).

## Can a developer describe just the additions?

The [SDK example](../evaluation/repository_coding/transfer/sdk-overhead-blocks.json)
at `04dc416f` reconstructs a recent production change. On the 623 eligible
files of `bc761cd5`, the subject of the change alone gave no patch. Three
statement examples, 949 UTF-8 bytes after serialization, reproduced the
Python source of `683c76ad`. The new upstream test passed and the five
controls tried in preflight stayed green. The examples repeated an entire
service calculation and the tuple argument layout. This is expensive for
a developer to supply and sensitive to unrelated changes.

1. Pin the [shorter plan](../evaluation/repository_coding/transfer/sdk-overhead.json)
   first. It uses 293 bytes, including the two function names. It gives
   the new field, call, term, limits and insertion points. This plan
   currently stops at the first unsupported operation.
2. Add general Python insertions to the Rust editor. Select a plain string
   in a sequence, a standalone call or one term of an addition. Use the
   same structural matching and identifier bindings in the original and
   final source. Require a unique anchor and a second run with no edits.
   Exercise changes of names, layout, unrelated terms, nested scopes,
   existing additions and conflicts outside the SDK.
3. Compare both plans on the original SDK source. Replay the shorter
   request on renamed variables and a changed surrounding calculation.
   Check each of the three additions independently by withdrawing just
   that addition. Include the upstream test, existing routing controls
   and separate boundary observations. Report exact matches, preserved
   behavior and any refusals.
4. Rerun the coding suites and update the instructions. This is a known
   production change. The SDK test and documentation changes are outside
   the requested Python edit. Reduced input size alone does not establish
   a reduction in developer effort.

### Results on the SDK routing change

The [Rust insertions](../runners/coding/src/operations/insert.rs) at
`06f736bf` reproduced the reviewed production file. The shorter request
used 656 fewer bytes of instructions. It still names all three
additions, their anchors, two functions, the new default and its upper
bound. Neither plan writes the SDK tests or documentation.

| Input | 949-byte statement examples | 293-byte insertions |
| --- | --- | --- |
| First parent of `683c76ad` | Exact, 19 passed | Exact, 19 passed |
| Two renamed local variables | Exact, 19 passed | Exact, 19 passed |
| Same renaming plus equivalent decode-time rounding | No match for the service assignment | Exact, 19 passed |

Each successful change fixed the upstream regression test and one
additional method, retained 17 passes and made no edit on repetition.
The extra method tries eight allowed delays, including zero and the
upper bound. It checks the deadline at equality and one millisecond
short, opportunity cost, queue time, speed and billing. Other methods
cover a missing field and seven invalid values. The upstream test and
an additional method failed in each of three copies with the field,
validation or time addition withdrawn individually.

Two full runs produced the same [record](../evaluation/reports/ocelot_transfer_20261227/overhead.json).
The variations used both a saved plan after a restart and a fresh search
of the modified snapshot. The observations cover a single supervised SDK
change. The earlier ticket miss remains. [Preview the edit](ocelot-coding-ability.md#describe-just-the-additions)
or [repeat the tests](../evaluation/repository_coding/transfer/README.md#supervised-sdk-routing-change).

## Distinguish a real cycle from a false alarm

A review of small Python changes in the five sibling histories identified
Ozagia `65b8a906`. On its parent `9a9508e7` two tasks that affect each
other can be reported as a dependency cycle. A neighbouring function
already filters the same records more narrowly. The fix has been
inspected. This is a development task.

At `127e3b9c` the [pilot](../evaluation/repository_coding/transfer/portfolio.py)
used all 1,311 eligible files and the real commit subject. The ticket
alone yielded no change. Two labelled examples say that mutual impact
is not a dependency cycle and a single dependency is acyclic. Two other
inputs are permitted for comparison. Only a pair of reciprocal
dependencies should produce the cycle. The parent has an existing
positive test for that case.

The [starting editor](../evaluation/reports/ocelot_transfer_20261227/portfolio-before.json)
offered 103 candidates. Two of them satisfied both labels, but agreed on
both comparison inputs. It withheld the patch without asking a question.
After restart and a third label for reciprocal dependencies, it exhausted
the budget after 31 trials. The upstream correction fixes two failures
in the separate review and preserves six passing methods.

1. Propose a stronger skip condition from another loop in the same file.
   Require the same collection parameter, matching existing predicate
   and shared uses of record fields. Bind the appropriate loop variable.
   Limit the added predicate to comparisons of literal fields and data.
   Reject shadowing, unavailable evidence and incompatible examples.
2. Pass the candidate through existing execution, competition, question
   and confirmation rules. The Rust graph must record the source of the
   condition. No particular project name, field or output is a rule.
3. Keep the inputs, checks and budget fixed. Require a question on the
   original two labels and no proposed change yet. Answer after restart,
   then compare with the historical patch. Check six upstream functions,
   a grid of 64 three-task graphs and a separate two-component example.
   Preserve controls and recheck the earlier SDK and Ozagia work.

### Results on the Ozagia cycle change

The [revised editor](../evaluation/reports/ocelot_transfer_20261227/portfolio-after.json)
at `663dffc9` added one candidate. The graph records the source as
`_critical_path` on line 314, the `edges` parameter and the `from` and
`to` fields read by both loops. The [implementation](../runners/coding/src/repair/loop_guard.rs)
can rebind a different loop variable. It preserves the existing
comparison and the order of the demonstrated conditions. It requires
a passing execution at the target site as well as a failing one.

| Stage | Previous editor | With the sibling condition |
| --- | --- | --- |
| Commit subject | Withheld | Withheld |
| Two labels, two permitted comparisons | No question in 6 trials | Asked about reciprocal dependencies in 8 trials |
| After restart, three labels | Withheld after 31 trials | Exact patch in 3 trials |
| Six upstream tests and two graph tests | No patch to check | Fixed 2, preserved 6 |

The editor repeated the two candidate successes and compared them on
the allowed inputs. On the disputed input it repeated their predictions
in isolation. No patch was offered until a label was supplied. One
competing operator change broke that new case. The surviving proposal
matched the production file exactly. The fixed tests were the upstream
impact cycle and the 64-case ring test. Two replays produced identical
records. [Try the CLI](ocelot-coding-ability.md#answer-the-ozagia-cycle-question)
or [reproduce the comparison](../evaluation/repository_coding/transfer/README.md#ozagia-cycle-question).
This example demonstrates selection from a supplied set of questions.
The developer designed the inputs after inspecting the change.

## Generate the comparison input from a pair of records

[Question selection in interactive synthesis](https://pldi20.sigplan.org/details/pldi-2020-papers/65/Question-Selection-for-Interactive-Program-Synthesis)
studies which questions are most useful when many programs still fit.
[Fast and Reliable Program Synthesis via User Interaction](https://web.eecs.umich.edu/~xwangsd/pubs/ase23.pdf)
discusses generating distinguishing inputs by mutating examples.
Our smaller question is whether a relationship **already present** in
one input can supply the missing comparison for another. Ocelot can
measure two rivals and ask about the first stable difference. It has
no distribution over programs and cannot infer the intended answer.

Remove both permitted questions from the same development task.
At `73976a62`, with the editor built at `663dffc9`, the editor stops
after two trials with both labels and no permission. Allowing `nearby`
alone costs six trials and still produces no question. Reversing,
duplicating or deleting list elements cannot turn a single directed
record into a reciprocal pair.

1. Add a separate `complete_pairs` permission, disabled by default.
   Look only at labelled inputs with identical other arguments. One
   list must contain two objects that differ only by exchanging two
   distinct strings or two integers. Another list must contain one
   object with those fields and the same two values in either order.
   Append a copy with those values exchanged, keeping the singleton's
   own other fields. Never transfer a result.
2. Test both example orders, renamed fields, unsupported shapes, type
   and size limits, duplicates and the combined 32-input limit. Give
   explicitly permitted inputs precedence. Record the two example
   indices, argument and fields when asking a generated question.
3. Compare no permission, `nearby` only, the two supplied questions
   and `complete_pairs` only, keeping the same source, two labels and
   32-trial budget. Require no proposed patch and a repeated difference
   before asking. On restart supply the same positive label in all four
   runs, even when unprompted. Compare patches and all eight independent
   review methods. A positive result demonstrates a supervised question
   on a known task. It cannot change the closed library score.

### Results with no supplied questions

The [four recorded runs](../evaluation/reports/ocelot_transfer_20261227/portfolio-inputs.json)
at `2a0bf67d` all started with the same two labels. Each used its own
session. A trial checks one candidate. A comparison trial can run many
inputs, so the third column counts just the initial **distinct calls**
tried on both rivals. The final two trials in each successful comparison
repeated the disputed call alone, once per rival.

| Permission | Trials before clarification | Distinct calls | Asked about a cycle |
| --- | ---: | ---: | --- |
| None | 2 | 0 | No |
| Nearby variations | 6 | 16 | No |
| Two supplied inputs | 8 | 2 | Yes |
| Pair completion | 8 | 1 | Yes |

The [new operation](../runners/coding/src/repair/questions/pairs.rs)
saw `from` and `to` exchanged between two impact records. It used that
exchange on the dependency record, leaving its kind intact. It asked
about exactly the same input as the version with supplied choices.
No run offered a patch before clarification. After restart the driver
supplied the same positive result even when no question was asked.
All four runs then proposed the same exact change in three trials,
fixing two failures and preserving six passes. Two full comparisons
gave identical records. The [CLI example](ocelot-coding-ability.md#answer-the-ozagia-cycle-question)
shows how to examine the question and supply the answer.

The gain here is identifying the missing example with less guidance.
It depends on a matching relationship elsewhere in the inputs, a
deterministic function, two successful rivals and permission to run
that new call. The developer still supplied the two initial cases,
identified the function and knew the correct answer.
