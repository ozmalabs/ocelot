# From a failure to a proposed repair

**Outcome on 27 December 2026.** Ocelot can propose and separately
[verify a reviewed Python change](ocelot-coding-ability.md#verify-a-reviewed-proposal).
It missed the independence goal. The two frozen editors each scored
zero on their ten new tickets in both conditions. After inspecting the
cases we [reproduced eight ticket repairs and thirteen assisted repairs](#what-the-revised-editor-recovered).
The study has no human timing observations.

## Original plan

Commit `a1639a28` recorded this plan on 27 December 2026 before the
independent tickets were opened or the search implemented. Starting
revision `77eb426b`. The [previous pilot](ocelot-coding-pilot.md#recheck-on-the-merged-editor) gave the same
answer to ten unaided tickets. It needed more detail every time. Supplying
55 demonstrations let the editor fix 31 failures and preserve 37 passes.

**Decision.** Can a developer give Ocelot a ticket and a repository and
receive a useful first proposal? The target is at least five accepted first
patches on ten new, separately authored requests, no new failures on the
selected checks and less developer time overall. Keep the original target
open if a dimension lacks evidence. Report a second, test-assisted condition
separately. In particular, a test written with a historical fix contains
information a developer reading the issue may never have had.

## Research and engineering choices

* [SWE-RPG](https://arxiv.org/abs/2608.09072) evaluates requirement recovery,
  planning and submission separately. Preserve the ticket, source binding,
  proposed operation, public observations and eventual decision. File rank
  alone says little about whether the desired effect is understood.
* A [study of fault localization](https://arxiv.org/abs/2610.25826)
  distinguishes reaching the relevant code sooner from actually correcting
  it. Use failing and passing executions to focus a bounded search. Measure
  the number of checked alternatives and keep unresolved cases.
* [TBar](https://arxiv.org/abs/1903.08409) studies recurring syntax repairs
  and the effect of localization and donor code. Use a small shared set
  of syntax transformations, with bindings and alternatives drawn from
  the supplied program. Keep search and release decisions in Ocelot's Rust
  graph. Preserve the earlier instructed editor.
* [SWEPatchTest](https://arxiv.org/abs/2610.18004) tests whether a suite can
  distinguish candidate patches. [SWE-Gate](https://arxiv.org/abs/2609.04167)
  separates functional success from review requirements. Preserve each
  first answer before grading it. Include unseen checks, scope, independent
  reference behavior, unchanged inputs, wrong-but-plausible edits and
  controls where the evidence is insufficient.
* [SWE-Bench Pro Verified](https://arxiv.org/abs/2609.08149) describes leakage
  and task quality failures. Split the public inputs and grading data.
  The native process receives typed observations and snapshots. Tickets
  confer no permission to run commands. Use disposable offline environments
  for the explicitly selected checks. Keep test code and the reference
  implementation outside the editable set.
* [METR's study design update](https://metr.org/blog/2026-02-24-uplift-update/)
  identifies task selection and parallel work as sources of timing bias.
  Record machine time as machine time. A time-saving conclusion needs
  humans, with time for clarification, waiting, testing, review and
  correcting wrong answers included on unresolved tickets as well.

## Execution order

```mermaid
flowchart TD
 A[Pin inputs and grading rules] --> B[Build the read-only evaluation boundary]
 A --> C[Derive candidate edits and bind them to source]
 B --> D[Use public failures and passing controls to test alternatives]
 C --> D
 D --> E[Exercise commands, evidence and refusals on development cases]
 E --> F[Freeze software, budget and selection]
 F --> G[Seal unaided answers before exposing any new test]
 G --> H[Seal first answers with a public reproducer]
 H --> I[Run held-out checks and review every proposed edit]
 F --> J[Try recent SDK subjects on their parent revisions]
 I --> K[Classify misses and improve a shared operation]
 J --> K
 K --> L[Recheck the pilot, publish results and verify the merge]
```

### A and B. Sources and separation

At planning time the five sibling repositories had zero open issues. The
SDK alone advanced, by 13 first-parent commits between `0c60e23c` and
`b30eb2807bd5484d65eda2cd92de95c7fc5ed5dd`. Reserve all 13 subjects,
including unsupported work, for a separate read-only transfer screen. The
working tree of Ozma has local changes. Read pinned Git objects only.

Use the [Verified dataset](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified)
at `78f471bf655a3137b2e8a75af1501690ec009ec3`, test parquet SHA-256
`030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25`.
Aggregate counts, without opening any issue, showed 33 Django entries
with a single removed and added line in one Python hunk. Select this
narrow group for a common offline runner and a tractable first repair
scope. Exclude tests, documentation, comments, whitespace-only edits,
non-local or sensitive work and tasks with no runnable regression
contract. Pin the exact filter in code before sampling. Sort by ascending
SHA-256 of `ocelot-repair-1/` followed by instance ID. Use the first ten
eligible entries. Preserve the selection record. Never exchange a case
because the editor failed. Report setup problems separately.

This is a local study on a preselected subset. It does not use the
[official evaluation environment](https://www.swebench.com/SWE-bench/guides/evaluation/).
The selector can count diff lines and screen scope. The agent and operator
author must have no access to reference changes, hidden tests, evaluator
commands or solution hints before answers are sealed. Public issue text
can include suggested code. Report that exposure. Keep third-party
snapshots, issue texts, patches and test files out of the repository.

### C through E. Capability

1. Bind a possible edit to syntax in the original snapshot. Use evidence
   from a ticket or a failing execution. A high lexical rank alone cannot
   authorize a replacement. Keep generation language-independent where
   grammar allows. Start with Python. Test ambiguity, name changes,
   Unicode, line endings, syntax errors, duplicates and budget limits.
2. For a caller with a trusted reproducer, let the graph request a
   bounded experiment. Each observation must belong to the requested
   revision, suite and trial. Keep a passing control when available.
   Reject partial, stale, empty and inconsistent results. Track attempted
   sites, rejections and the check that permits a proposal. Never write
   the original working tree or start an unattended worker.
3. Integrate the capability into the coding interface. Check it on
   invented tasks and previously inspected examples only. Compare against
   the current editor. Record decision evidence and recheck the final
   source with a separate test where possible.

### F through J. Freeze and score

* Freeze code, inputs and resource limits at a Git revision before
  reading the selected requests. Give each case a clean state, one
  externally submitted answer per condition, at most ten minutes per
  condition and at most 256 internal candidate checks. Report attempts
  separately. Time for preparing checkout and dependencies is separate.
* Condition one receives the original issue and the base repository.
  No new regression test or hints. Record the original editor under the
  same inputs. Seal all ten answers. The SDK screen uses only commit
  subjects and eligible parent files, under a separate denominator.
* Condition two starts from the same parent and additionally receives
  an executable public reproduction of the first failing check. It may
  inspect public failures and run local checks. The evaluator retains
  the other failing checks and regression tests. Do not feed a private
  result back to the agent. Publish the first answer even if it fails.
* Check parent and upstream repair on the same tests as each proposal.
  A valid fix must recover the failures, retain the existing passes,
  preserve unrelated code and survive review. Record separately exact
  reference agreement, equivalent behavior with distinct source, partial
  repairs, false positives, refusals and invalid controls. An unrun test,
  a changed test suite or an evaluator error cannot count as a pass.
  A passing public reproduction alone earns no acceptance credit.

### K and L. Learn and recheck

After scoring, mark all exposed cases as development data. Keep the
first reports unchanged. Verify an improvement on distinct inputs and
replay the earlier supervised cases. Publish failures and the reproduction
procedure beside the successful cases. Repeat focused tests on the merged
editor and verify the remote revision. Deployment and live worker policy
are outside this work.

## First result and second decision

The [original records](../evaluation/reports/ocelot_repair_20261227)
use the frozen editor at `906b3c0f`. It asked for clarification on all ten
tickets. The old editor needed clarification nine times and exceeded its
input limit once. The new editor ranked the target file among ten leads
six times. The assisted editor spent 719 candidate runs, made two
proposals, withheld five and had three unavailable checks. One proposal
broke five existing checks. Another passed the listed tests
but failed a [separate default-behavior check](../evaluation/reports/ocelot_repair_20261227/counterexample.json).
The [additional grading run](../evaluation/reports/ocelot_repair_20261227/regrade.json)
uses a corrected subtest observer and requires every method sharing a
description to pass. It preserves the original answers and the original
failed setup results. Three of fourteen labelled failures already passed
on the parent. All three are on tickets with another genuine failure. The
strict original acceptance rule leaves those three tickets uncredited.
Across 496 methods the corrected observer reproduced eleven labelled
failures and 479 expected passes. Seven tickets had valid controls.

The SDK subject screen produced no patch. Four subjects touched existing
eligible sources. Both editors ranked a relevant file among their first
ten leads on all four, twice in first place. After inspection, the supervised
[cache comparison plan](../evaluation/repository_coding/repair/sdk-cache.json)
used four examples and two original files. The native editor extracted a
validation helper, imported it by a checked sibling path and split an
implementation behind two public entry points. The [replay](../evaluation/reports/ocelot_repair_20261227/sdk-guided.json)
fixed one failure and retained nine passes on both original and renamed
inputs. This is a demonstration of the instructed operations.

### Follow-up declared before sampling

Keep those ten Django tickets as development inputs. They exposed three
specific gaps. A ticket offering two code lines separated by prose did
not bind. A missing setting could be passed from the calling object. A
passing edit could invert a general condition far from the requested effect.
Use the same evidence graph to follow declarations and local examples,
to distinguish a missing argument from an incorrect condition, and to
withhold a proposal that depends on an ungrounded reversal. Check both
repairs and refusals on separate examples.

Freeze again. Use exactly the next ten eligible entries in the **same**
ordering with no overlap, retries or substitutions. Use the same source
selection, first failing method, time and trial budgets, including the
stricter rule for invalid controls. Collect the first frozen repair editor
as an additional ticket-only comparison. Do not inspect solutions or
tests for this cohort until all answers for their condition are sealed.
Record setup errors. Report the two independent samples separately and
keep the original decision visible, whatever the follow-up result. No
machine run measures human effort.

### Follow-up editor and constraints

The follow-up revision is `e11d199f61da8a798c18a417d23dfa813337adb0`.
Its local debug binary has SHA-256
`d2df44d628c20e278f6b83fb0ce5cbb9f7ea757f3fa055378bdcc26d794e53c2`.
The same binary replays the exposed sample. Compare its new unaided
answers against both `77eb426b` and `906b3c0f` on identical bytes. Use
the corrected observer for both public and held-out executions. Count
an unavailable or already passing first check explicitly. Publish every
case even when a parent or reference fails the strict rule. The remaining
eligible cases beyond these two groups are outside this comparison.

### Development replay

The [exposed replay](../evaluation/reports/ocelot_repair_20261227/development.json)
checks the same ten inputs, test inventory, parent and reference outcomes
as the corrected first grading. The follow-up binary used the tickets
and the first failing method again, after the operator authors had seen
the answers. The following counts describe reproduction on known cases.

| Condition | Proposed | Exact upstream source | Credited | Fixed on credited cases | Preserved on credited cases |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ticket | 5 | 5 | 5/10 | 5 | 150 |
| Ticket plus public check | 9 | 8 | 7/10 | 7 | 195 |

Both revisions for 11119 passed both additional formatting checks. The
assisted edit for 13964 now obtains a predicate from a related method in
the same class. It preserves all 36 existing passes. In the three cases
with invalid controls, 12125 matched upstream with a reproducer, 11477
used different local names for the same dictionary comprehension and
15098 had no proposal. The editor lacks a grounded operation for changing
the cardinality of the repeated pattern in that last request. All three
remain uncredited. A single case can include several labelled failures.

## Follow-up result

The [disjoint selection and seals](../evaluation/reports/ocelot_repair_followup_20261227)
are fixed. All three editors ranked the relevant file in their first ten
on all ten tickets and ranked it first five times. **All thirty unaided
answers requested clarification.** Better file location did not produce
a patch.

The [assisted run](../evaluation/reports/ocelot_repair_followup_20261227/assisted.json)
spent 885 candidate trials including confirmations. Its ten calls took
635.136 seconds summed across workers, excluding checkout and setup.
Four proposals passed their public check twice. Four searches withheld
a proposal, three of them after 255 trials without enough budget for
a further trial and confirmation. Two public checks were unavailable.

| Issue | What happened after the public pass | Review |
| --- | --- | --- |
| 14017 | Replaced `not isinstance(...)` with `isinstance(...) is None`. Passed all 149 listed checks. | [An unrelated operand was accepted](../evaluation/reports/ocelot_repair_followup_20261227/counterexample.json). Both parent and reference reject it. |
| 11133 | Bypassed the content conversion. | 14 regressions. The 3.10 reference also failed its new test. |
| 13109 | Tested whether a Boolean method returned `None`, bypassing validation. | Two regressions. |
| 16485 | Replaced a calculated precision with an unrelated setting. | Seven regressions. |

The [original grading](../evaluation/reports/ocelot_repair_followup_20261227/grade.json)
established valid controls on eight of ten. On nine measurable parents
it reproduced 14 labelled failures and 724 passes in 744 test methods.
The reference fixed 13. The first public label on 15987 resolved to
two methods, which blocked public execution. Grading accounted for both
methods. The older checkout for 7530 could not import its dependencies
on 3.10. All ten tickets stay in the denominator.

**Decision.** The follow-up scored zero accepted first proposals in each
condition. Neither the independence target nor the preservation target
was met. There are no measured developer times. The [paired timing
protocol](../evaluation/repository_coding/repair/README.md#measuring-developer-time)
is ready for a prospective study, with fresh tasks and volunteers.

### Response to the misses

Everything inspected so far is now development data. Retain both original
measurements. Avoid further sampling from this subset. The next engineering
work addresses three observable weaknesses.

1. Recheck environment failures separately. Preserve the original public
   inventory and receipts. Use the independent counterexamples whenever
   the same inputs are replayed.
2. Require evidence for an edit that can bypass validation or discard a
   computed value. [Research on filtering during patch search](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ESEM.2026.77)
   highlights both cost and lost correct fixes. Keep counts of proposals,
   trial costs and abstentions. Rerun the working cases. Exercise false
   positives and useful edits on unrelated source with renamed bindings.
3. Bind a directional request to actual code, including natural names of
   fields, continuations of a conditional expression and missing arguments.
   Let developers supply a new distinguishing input on the same saved
   request. [Research on evolving behavioral constraints](https://arxiv.org/abs/2604.04580)
   and [regression recovery](https://arxiv.org/abs/2612.41320) motivates
   rechecking each replacement against the original failure and preserved
   behavior. Keep all changes as reviewable proposals. A correct abstention
   still counts as zero repairs.

## What the revised editor recovered

**K. Development after both samples.** [Initial
replay](../evaluation/reports/ocelot_repair_20261227/replay.json) and
[follow-up replay](../evaluation/reports/ocelot_repair_followup_20261227/replay.json)
use the editor at `2bef591b`. Each replay verifies the same source, grading
inventory, parent and reference results, then applies the corresponding
extra behavior checks. The initial public observer had already been
corrected by this point. **All 20 cases were known to the operator
authors.** Keep the two original zero scores above.

| Exposed set | Input | Patches | Credited | Failures fixed | Passes preserved | Candidate runs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| First ten | Ticket | 5 | 5 | 5 | 150 | 0 |
| Second ten | Ticket | 3 | 3 | 4 | 331 | 0 |
| First ten | Ticket and a failing method | 9 | 7 | 7 | 195 | 33 |
| Second ten | Ticket and a failing method | 6 | 6 | 11 | 599 | 45 |

Counts of fixes and preserved passes refer to credited cases only. The
two conditions overlap. Every ticket-only success also worked with the
extra method. The **8/20** ticket proposals matched upstream exactly.
Of the **13/20** credited with a check, 12 matched exactly and one
had the same parsed Python. All proposed changes preserved the measured
passing controls. Two additional assisted proposals were ineligible
because their parents already passed a required failure. There were 78
candidate runs including rechecks. The first attempts took 1,604. The
revised search knew these cases and the first observer changed, so these
numbers describe search cost on the two runs.

Some tickets gave considerable implementation guidance. In 11066 and
11163 the complete added line appeared in the issue. In 13109 the author
named both manager roles, in 11119 the setting to honor and in 14787
the desired wrapper behavior. The text of 16255 included a suggested
workaround. Tickets 14580 and 10880 reported a missing import and a
malformed query. Treat the eight ticket recoveries as a mix of applying
instructions and inferring a change.

### What changed in the editor

* The [native search](../runners/coding/src/repair/trace.rs) joins public
  failures to executable lines, then finds syntax edits and related calls
  in the supplied source. The [decision graph](../runners/coding/src/evidence/repair.rs)
  can reject a reversal without a passing control at the site, record
  alternative explanations and withhold a tie. A public improvement
  requires all selected methods to pass twice on the same candidate.
* Edited code must retain the requested file and named operation. New
  operations follow inherited and recursive calls, distinguish an input
  from a filtered copy, preserve metadata on partial application and
  use evidence from both sides of a binary operator. The last operation
  repaired 14017 while retaining rejection of unrelated operands. The
  corrected forwarding in 11119 kept both literal and default formatting.
* Two public passes can still be ambiguous. In 16485 two competing
  arithmetic edits passed. Ocelot withheld both. In 11133 it found no
  supported replacement. Those decisions earn zero. For 15987 and 7530
  the first public check was still unavailable.
* The [compatibility record](../evaluation/reports/ocelot_repair_followup_20261227/compatibility.json)
  preserves separate observations. On Python 3.9.25 the reference for
  11133 fixed the failure and retained 64 passes. The first proposal
  still lost 14. On Python 3.7.17 the listed failure for 7530 already
  passed. The method containing the actual added test lines failed on
  the parent and passed upstream with 59 controls preserved. No alternate
  observation replaced an original grade.

### From a public pass to a review

The independent counterexamples motivated a second check after search.
[The guide](ocelot-coding-ability.md#verify-a-reviewed-proposal) shows
how to record a separate test of a saved answer. The reviewer chooses
the tests after inspecting the proposed source. The observer checks the
source, patch and revision digests against the saved request, then tests
both versions in fresh processes. The native comparison can report a
regression even when the original failure has gone away.

Follow-up checks on invented programs also exposed two integration
errors. A checked request could ignore the integer examples accepted by
the preview, or change an unrelated function after a reviewer named the
intended one. At `20bfdda2` both routes respect these constraints. New
cases exercise the distinction between an example that teaches a rule
and a final example that rejects one. At `418b6c26` a trusted external
test can clarify a saved question on the same source. At `74fc62d0` the
reviewer can evaluate the entire proposed Python change separately.

The [saved SDK request](../evaluation/repository_coding/repair/README.md#verify-the-sdk-proposal-after-review)
was checked as a two-file change with the original
ten tests and an additional layout check. It fixed one failure and
preserved ten passes. A deliberately wrong boundary edit in the
[verification tests](../tests/test_repository_verification.py) fixed the
reported case but regressed both neighbors. The comparison retained both
regressions. Neither test grants write or learning permission.

### Recheck and decision

**L. Reproducibility.** The [validation record](../evaluation/reports/ocelot_repair_validation_20261227.json)
compares the clean build at `74fc62d0` with both exposed replays and
the earlier [guided pilot](ocelot-coding-pilot.md). All 803 selected
Python checks passed. Debug and release each passed the same 167 native
checks. All 40 development answers agreed on decisions, patch digests,
trials, checks and control outcomes. The first five guided changes
reuse the archived parent observations. The other five rerun the parents.
The candidate checks cover 68 named outcomes on the original sources and
68 on the renamed versions. The corresponding Ozagia upstream reference
passed 17/17 on tmpfs and 16/17 on this machine's Btrfs mount. One
console check depends on consistent device numbers for an open file
and its lock. The proposed patch and the reference both exhibited that
environmental failure. The [pilot instructions](../evaluation/repository_coding/pilot/README.md)
describe the scratch directory choice.

Use Ocelot for **reviewed, bounded changes**. A developer can supply a
precise operation or examples, add a failing reproduction and preservation
checks, inspect the search and evaluate a saved proposal against unseen
behavior. Only a small set of Python edits supports the failure-driven
search. General multi-file planning still needs worked instructions.
There is no estimate of autonomous success for this revised build on
fresh work. The next independent decision needs a separate task author,
a frozen editor and test budget, and a [timed human comparison](../evaluation/repository_coding/repair/README.md#measuring-developer-time).
Do not draw another sample from these exposed tasks or use a later
successful replay to replace a first submission.
