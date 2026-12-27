# Learning which repair is wanted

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
