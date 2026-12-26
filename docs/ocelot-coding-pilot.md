# Can Ocelot take a maintenance ticket?

26 December 2026 · [Plan and sampling protocol](ocelot-coding-pilot-dag.md) ·
[Try the editor](ocelot-coding-ability.md) ·
[Reproduce the trials](../evaluation/repository_coding/pilot/README.md)

**Ocelot completed 0 of 10 tickets from the request and repository alone.**
It asked for clarification every time. With worked examples written after
seeing the solutions, it could make all ten changes. The two supervised
groups passed 68 selected checks, fixing 31 failures and retaining 37
passes. The instructor supplied most of the new logic. Use it today for
supervised edits where a reviewer can recognise a correct transformation
and run the relevant tests.

## First proposals

We froze the editor at `9da74ba9` and screened 454 commits for two changes
per repository. No open issues were available in the five repositories
when the pilot started. The [ten reconstructed tickets][contracts] describe
public behavior and constraints. They omit edit locations and instructions.
The author used commit messages, documentation and checks to write the
requests. The archive records selection exceptions and prior exposure.
Every first response was [saved before checking the historical implementation][first].

| Input and method | Relevant file first | Complete patches | Generation time for all ten |
| --- | ---: | ---: | ---: |
| Eligible Git parent, word overlap and frozen editor | 2/10 | 0/10 | 2.82 s |
| Eligible Git parent, Ocelot search and frozen editor | 4/10 | 0/10 | 8.12 s |
| 16 files including an answer, overlap and frozen editor | 4/10 | 0/10 | 0.20 s |
| Same 16 files, Ocelot search and frozen editor | 8/10 | 0/10 | 0.20 s |

The overlap script selects one file by word overlap. Ocelot suggests up to
ten leads and separately checks the requested declarations. A relevant
file was in its first ten for nine tickets. Its strongest lead can still be
wrong. Supplying the relevant file, then a declaration and an example of
the desired behavior left every ticket unresolved. Five [explicit fragments][hints]
produced edits. None fixed a failing check. The other five had no fragment
trial. Finding a location solves only part of the problem.

### What the checks measured

The table shows the best relevant rank in Ocelot's original repository
search. The two check columns count the observations on the original parent.
Both [control implementations][checks] fixed every initial failure and
retained every passing check. The last column records later development
in the [first group][dependencies] and the [second group][remaining].

| Repository and change | Rank | Failed | Passed | Supervised plan |
| --- | ---: | ---: | ---: | --- |
| OzmaOS · guest budget `c36b0018` | 2 | 5 | 3 | 8 passed |
| OzmaOS · document deltas `70393ad5` | 9 | 1 | 1 | 2 passed |
| SDK · mixed storage layouts `cf589cb9` | 1 | 7 | 7 | 14 passed |
| SDK · unsaved browser layout `0a150e45` | 3 | 1 | 1 | 2 passed |
| Ozma · edition picker `3569955f` | Outside top ten | 9 | 6 | 15 passed |
| Ozma · discovery pagination `647b31d8` | 7 | 1 | 3 | 4 passed |
| Studio · landmark import `8652db26` | 1 | 1 | 1 | 2 passed |
| Studio · traversal summary `21a47bdf` | 1 | 1 | 1 | 2 passed |
| Ozagia · verifier status `cea510cb` | 2 | 4 | 13 | 17 passed |
| Ozagia · fleet measurements `a94d40fd` | 1 | 1 | 1 | 2 passed |
| **Total** | | **31** | **37** | **68 passed on ten tasks** |

Some rows count broad browser programs, others individual tests. The
historical traversal change also edited an HTML file outside the editor's
input. The instructed JavaScript creates the status element at runtime.
All executions used local disposable archives. Generation ran no target
program and kept no memory between tasks.

**The direct control had an advantage.** The current Codex session wrote
the tickets and the [ten direct patches][direct]. It knew the paths, test
examples and documentation, and could read the whole parent tree. It took
325.1 seconds in total from opening each task for direct editing to saving
its first patch, excluding task design and test execution. Every patch was
submitted within ten minutes and before project test feedback. The second
control was each historical change. Both passed all 68 selected checks.
This establishes that the checks are achievable. The direct run cannot
estimate performance against an independent coding agent or time saved
by a developer.

## What changed after the trial

The frozen editor could adapt expressions but had no way to demonstrate
a sequence of statements around an existing loop, dictionary or call.
The new editor can learn such a change, preserve specified subtrees,
check counterexamples and add parameters. An instructor can identify a
file by co-declared functions. The editor checks every step again on the
finished source, including the identities of the operands.

We chose five tasks suited to these operations after examining the answers.
The [linked instructions][linked] contain 18 lessons, 21 editing steps,
five file selectors and 14 references between steps. The compact instruction
text totals 8,318 bytes. For example, the SDK plan supplies the storage
fallback algorithm. Ocelot locates the handler, matches its inputs, inserts
the logic and rechecks the result. There was no separate operator for the
SDK. The ticket-only run remained at 0/10.

| Development test | [Initial plans][development] | [Linked plans][dependencies] |
| --- | ---: | ---: |
| Original source, all checks passing | 5/5 | 5/5 |
| Same task with local names changed, all checks passing | 3/5 | 5/5 |
| Prior passing checks broken on renamed sources | 2 | 0 |
| Conflicting file or missing required statement, patch withheld | 10/10 | 10/10 |
| Original and renamed proposals needing no second edit | 10/10 | 10/10 |

The two failures matter. One step learned the actual name of a result or
an index. A later step used the spelling from the worked example. The
patch could pass its structural recheck, look complete on a second run
and fail in execution. Explicit inputs now resolve names from earlier
steps on the same file. The editor repeats that lookup on the final
revision. All five original patches stayed byte-identical. The same two
failed variants were used to develop the repair. This is evidence of a
specific fix, with no independent estimate of generalisation.

### What did the plans cost?

The five patches added 4,933 bytes of source, counting indentation and
line endings. The 8,318 instruction bytes include the examples, JSON
and steps. After saving the 18 lessons, repeating the steps took 797
bytes plus the lesson IDs and source selection. This compares amounts
of text. We did not time an instructor writing or reviewing these plans.

The [checkpoint comparison][retention] restored each version of the
saved world and reused its lessons on the five renamed files.
Every patch matched its recorded result. Keeping only
identifier references requested by other steps reduced the number of
identifier records from 136 to 26. The five requests added 109,560 bytes
to a saved empty world, down from 127,721 bytes. This is a single-file
measurement per request. Whole-repository search and conversation history
have different costs.

### Can Ocelot plan the steps?

In a follow-up, we kept the same 18 worked examples and identified the
required results using [seven goal instructions][goals]. They named
11 of the 18 lessons. Ocelot followed the inputs back to the other seven
and scheduled all 21 edits, including three explicit parameter additions.
Changing the order of the examples made no difference.

The [first schedule][first-goals] reproduced four of the five changes on
both source versions. For the remaining Ozagia change the planner first
preserved a loop body, then edited statements inside it. The final check
detected the changed body and withheld the patch in both cases.

The [second planner][scheduled] moved that operation after the edits
inside the loop. It retried from the original inputs and required the
complete output bytes to match the provisional version. All ten patches
now matched the previously tested versions and needed no second edit.
Ten producer omissions, five conflicting files and five missing statements
all stopped without a patch.

| Text the instructor provided across five tasks | Ordered steps | Named goals |
| --- | ---: | ---: |
| Instructions with saved lessons, excluding the IDs | 797 bytes | 569 bytes |
| Instructions including the worked examples | 8,318 bytes | 8,090 bytes |

Goal planning reduced the repeat instructions by 29%. Including the
worked examples, the reduction was 2.7%. The instructor still supplies
the algorithm, the names of required results and the links between
lessons. The repair resolves a structural ordering conflict. It has no
access to runtime test feedback.

### Did every edit matter?

[Removing a hunk][withdrawals] from a direct control triggered a check
failure in 44 of 57 trials. Eight removals were undistinguished, two
failed to build, one produced an invalid program and two timed out.
[Two extra guest-budget checks][supplement] distinguished three of
the eight missed cases.

With the linked plans we withdrew each of the 21 editing steps. Ten
requests stopped at a missing dependency, nine caused test failures,
one browser run timed out and one removal passed everything. That
last step checked event sequence continuity. A [separate probe][continuity]
shifted a valid event stream to simulate clipping, then skipped the final
sequence number. Every version accepted the contiguous projection. Only
the parent and the version missing that step also accepted the gap.
This probe came after the original score. Keep its result separate.

## Can two examples teach a third edit?

We [screened 3,943 first-parent revisions][transfer] across the five
repositories, excluding previously scored changes. Out of 148 groups with
three distinct, similarly shaped old snippets, the frozen learner at
`36b05faf` reproduced both teaching pairs in 11. The sampling limits gave
eight trials across OzmaOS, Ozma and Ozagia. Neither the SDK nor Studio
supplied a qualifying group. All predictions were sealed at `1e3e8d73`.
Seven trials took all three snippets from the same file.

* [First attempt][scores] matched all eight third replacements in isolation.
  **Zero of eight** original whole files received the requested edit alone.
  Six had several possible sites. Two examples were pieces of larger expressions.
* [After inspecting those failures][choices], naming the enclosing function
  resolved four cases. In a separate run the instructor chose an offered
  identifier binding using the known target line for all six ambiguous
  files. All six results matched the entire expected file. Reframing one
  Rust continuation as an expression resolved a seventh. The original
  Python file in the last case failed Python's own indentation check on
  line 758. Ocelot now also stops there.

This comparison measures exact source edits. A whole-file success requires
unchanged bytes outside the one selected hunk. It makes no claim about
compiling the rest of a historical revision or implementing a whole ticket.

## What happened on the next 19 commits?

We fixed the [window and method](ocelot-coding-pilot-dag.md#a-subsequent-window--independent-commit-subjects)
after fetching 14 more SDK commits and five Ozma commits. The other three
repositories had no new commits at this cutoff. The editor at `23c00e6c`
saw each commit subject and the eligible files in its parent. It asked
for clarification [19 times][arrivals]. These shorter requests belong
in their own group. In particular, a later parent can contain earlier
solutions.

| Modified files counted in the parent | Subjects with targets | Ocelot first | In ten leads | Word overlap first |
| --- | ---: | ---: | ---: | ---: |
| All eligible paths | 13 | 6 | 10 | 5 |
| Exclude likely tests and conformance files | 12 | 6 | 9 | 5 |

We [scored paths][locations] after sealing all the replies. The second
row can include workflows. Seven subjects had no existing implementation
path to rank under that definition.

### What could a detailed instruction accomplish?

For the first eligible change in each repository, an instructor used the
parent, subject and changed tests to write a [plan][new-plans]. Both
[first patches][sealed] were saved before running them or reading the
target implementations. Neither required a second instruction to pass
the [selected suites][new-checks]. Both were stable on a second application.

| Task | Instruction bytes | Failing checks fixed | Existing passes preserved | Outside this test |
| --- | ---: | ---: | ---: | --- |
| SDK `2cbd663d` · cache byte totals | 1,456 | 15 | 15 | Missing pieces and recovery budgets |
| Ozma `ffdf465e` · playback transcript checker | 3,487 | 1 | 8 | Kotlin, device operation and shell orchestration |

These are two parts of larger changes. The instructor supplied control
flow and most of the new logic. In the SDK case, [500 readings][probes]
across five cache sizes agreed with separately observed byte counts.
For playback, changing one number at a time exposed **26 disagreements**
between the candidate and the historical program. The candidate alone
accepted seven inputs. The historical program alone accepted 19. Most
differences involved restoration. A green suite of nine checks did not
settle the timing requirements.

### Which conditions did Ocelot infer?

We inspected the historical validator and producer before writing the
[revised lesson][repair]. The instructor specified which readings to
compare, where to use them, some other time limits, 26 labeled examples
and nine additional checks. Ocelot inferred a maximum saved position of
3,950 ms, at most 250 ms between any two of the three restored readings,
a return at least 150 ms after the held position and a resumed frame at
least 150 ms after **both** seek and playback. These values refer to the
fixture in the trial.

When the 800 ms return after a 650 ms hold was withheld, the editor
asked whether that pair should pass. The reference accepted the transcript.
Adding that one row resolved the ambiguity. Flipping a separate check
blocked the patch. The [replay][guard-results] verifies all 35 labels
against complete transcripts. Each of those transcripts differs from
the control and all 1,554 inputs below.

| Playback variations | Inputs | Reference accepts | Original disagreements | After repair |
| --- | ---: | ---: | ---: | ---: |
| One number changed | 1,042 | 421 | 26 | 0 |
| [Several timings changed together][joint] | 512 | 66 | 51 | 0 |

The additional inputs were fixed before fitting the new conditions.
The reference is an observed implementation. Agreement on these inputs
cannot establish its correctness on all possible transcripts or the
behavior of a device. The revised plan took 4,509 bytes, **1,022 more**
than the first plan. That cost matters when deciding whether to teach
a rule. The SDK replay removed spaces from a blank line and reproduced
the original 500 readings. All 39 selected checks still passed.

## How much did the editor contribute on the other five tickets?

For the [remaining plans][remaining-plans], the instructor adapted the
known direct solutions into Python, JavaScript and Rust statement
examples. Ocelot selected a file by declarations, bound the operands,
applied the examples and rechecked the resulting source. The instructor
supplied the algorithms, including the guest reservation policy, document
encoding and recovery logic. The [first attempts][remaining-first] and
[successful checks][remaining] are separate records.

The [comparison][matrix] varied both the editor and the instructions.
Each success required the entire patch to match the checked bytes.
The same table holds on the five sources with changed local names.

| Editor and instruction | Guest budget | Document history | Edition picker | Pagination | Traversal | Total |
| --- | --- | --- | --- | --- | --- | ---: |
| Original editor, first plans | Asked | Asked | Asked | Asked | Passed | 1/5 |
| Original editor, revised plans | Asked | Asked | Passed | Asked | Passed | 2/5 |
| Revised editor, first plans | Asked | Passed | Asked | Asked | Passed | 2/5 |
| Revised editor, revised plans | Passed | Passed | Passed | Passed | Passed | 5/5 |

The editor recognised an exact multiline Python string on the input
side, distinguished keyword labels from variable uses and accounted
for helper-local names. A helper still cannot hide a captured value.
The instructor made three changes. For the guest budget, include the
earlier assignment to the flag being updated. For the picker, keep the
branch after the deleted check so the new state is recognisable. For
pagination, choose a temporary that leaves an existing binding intact.

The final 37 lessons produced 38 editing steps. The five patches fixed
17 checks and retained 14 passes. Each renamed file yielded exactly
the corresponding renamed output. Each second application required no
edits. A duplicate file and a changed anchor for each plan produced ten
refusals with no partial patch.

These instructions took **27,195 bytes for 13,752 bytes of added source**.
Only the steps would take 1,299 bytes on reuse, plus the lesson IDs.
The two groups together used 55 lessons. The 68 passing checks establish
supervised execution on these known tasks. They give no estimate of how
often Ocelot will solve a fresh ticket or save an instructor time.

## Reusing a complete request

The [ten-plan trial](../evaluation/reports/ocelot_coding_reuse_20261226.json)
started with one empty world. Teaching all ten plans took **35,285 bytes**
of instructions, including 55 worked lessons. We used named goals for the
first five. Saving the plans, proposals and ten behavior comparisons added
349,215 bytes to the checkpoint.

We restored that checkpoint twice. Each run supplied the same ten files
with local names changed and made one new proposal per file. The
[request ID interface](ocelot-coding-ability.md#review-reuse-and-test)
reused the instructions and bound them to the supplied source.

| Input in addition to the files | Patches matching the checked versions | Growth after ten proposals and ten new comparisons |
| --- | ---: | ---: |
| 55 lesson IDs and 1,868 bytes of steps | 10/10 | 275,092 bytes |
| 10 request IDs | 10/10 | 273,300 bytes |

The new interface saved 1,792 bytes across those ten repeats. Its main
benefit is that the caller can repeat a plan without reconstructing the
steps. Changing a required anchor in each file led to ten requests for
clarification with no partial patches. No replay inherited a test result.
The trial attached previously observed outcomes only after verifying the
exact patches and source hashes. It ran no sibling applications. The
separate behavior runs above checked those patches.

Saving the extra evidence also has a cost. A [repeat of the earlier
five-plan measurement](../evaluation/reports/ocelot_coding_retention_replay_20261226.json)
at `71a18da8` used the original ordered steps and no behavior comparisons.
Growth was 110,080 bytes, 520 more than the earlier 109,560. The five
older sets of lesson IDs still worked after loading the checkpoint.

## Recheck on the merged editor

On 27 December the merged editor at `349845c2` repeated all ten contracts
against their pinned parents. Every ticket alone still yielded a request
for clarification. With the same 55 worked lessons, the generated changes
passed 68 selected project checks. Comparing with the parent observations
gives 31 recovered failures and 37 preserved passes. The renamed variants
also passed all 68 checks. The variants reuse the tasks and test suites.

The [verification record](../evaluation/ocelot_utilisation/verification.json)
includes the replay digests under `merged_coding`. In the separate
checkpoint trial, teaching added 321,917 bytes. Repeating with lesson IDs
added 248,751 bytes and repeating by request ID added 246,899 bytes. Both
methods reproduced all ten checked variants. The five goal schedules and
the two earlier repairs also reproduced their recorded case outcomes.
See the [replay instructions](../evaluation/ocelot_utilisation/README.md#merged-editor).

## Decision

For repeated, well-specified edits, compare with a programmable structural
refactoring tool such as [ast-grep](ocelot-coding-ability.md#comparison-with-ast-grep).
For repository work the next useful measurement is a prospective trial with
requests written independently of the operators, a timed developer comparison
and a separate review of unintended changes. Keep the threshold of five
accepted first proposals out of ten, no selected regressions and a net time
saving across all ten. The first threshold is unmet and time savings remain
unknown. The new evidence also identifies a practical next capability —
derive a missing step from a failing observation with less code supplied in
the lesson.

[contracts]: ../evaluation/repository_coding/pilot/contracts.json
[first]: ../evaluation/reports/ocelot_coding_tickets_20261226.json
[hints]: ../evaluation/reports/ocelot_coding_ticket_hints_20261226.json
[checks]: ../evaluation/reports/ocelot_coding_ticket_checks_20261226.json
[direct]: ../evaluation/repository_coding/pilot/direct.json
[withdrawals]: ../evaluation/reports/ocelot_coding_ticket_withdrawals_20261226.json
[supplement]: ../evaluation/reports/ocelot_coding_ticket_supplement_20261226.json
[development]: ../evaluation/reports/ocelot_coding_development_20261226.json
[linked]: ../evaluation/repository_coding/pilot/linked
[dependencies]: ../evaluation/reports/ocelot_coding_dependencies_20261226.json
[retention]: ../evaluation/reports/ocelot_coding_retention_20261226.json
[goals]: ../evaluation/repository_coding/pilot/goals.json
[first-goals]: ../evaluation/reports/ocelot_coding_goals_first_20261226.json
[scheduled]: ../evaluation/reports/ocelot_coding_goals_20261226.json
[continuity]: ../evaluation/reports/ocelot_coding_continuity_20261226.json
[transfer]: ../evaluation/reports/ocelot_coding_transfer_20261226.json
[scores]: ../evaluation/reports/ocelot_coding_transfer_scores_20261226.json
[choices]: ../evaluation/reports/ocelot_coding_transfer_hints_20261226.json
[arrivals]: ../evaluation/reports/ocelot_coding_arrivals_20261226.json
[locations]: ../evaluation/reports/ocelot_coding_arrivals_locations_20261226.json
[new-plans]: ../evaluation/repository_coding/pilot/arrivals
[sealed]: ../evaluation/reports/ocelot_coding_arrivals_plans_20261226.json
[new-checks]: ../evaluation/reports/ocelot_coding_arrivals_checks_20261226.json
[probes]: ../evaluation/reports/ocelot_coding_arrivals_probes_20261226.json
[repair]: ../evaluation/repository_coding/pilot/repair/playback-lifecycle.json
[guard-results]: ../evaluation/reports/ocelot_coding_guard_repair_20261226.json
[joint]: ../evaluation/repository_coding/pilot/joint.py
[remaining-plans]: ../evaluation/repository_coding/pilot/remaining
[remaining-first]: ../evaluation/reports/ocelot_coding_remaining_first_20261226.json
[remaining]: ../evaluation/reports/ocelot_coding_remaining_20261226.json
[matrix]: ../evaluation/reports/ocelot_coding_remaining_matrix_20261226.json
