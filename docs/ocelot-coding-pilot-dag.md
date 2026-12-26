# From a ticket to a checked change

Plan recorded on 26 December 2026, starting at `6a3b1ae9`.
[Why measure this](ocelot-coding-research.md#the-next-useful-comparison) ·
[Results and limits](ocelot-coding-pilot.md) ·
[Replay](../evaluation/repository_coding/pilot/README.md)

**Outcome.** The trial and development steps ran. The milestone remains
open. Ocelot completed zero of ten requests unaided. Two supervised
groups of five plans fixed 31 failing checks and preserved 37 existing passes.
A developer time comparison remains unmeasured.

**Decision.** Can I give Ocelot a well-specified maintenance request and
a repository revision and get a patch worth reviewing? The proposed
milestone is five accepted first proposals out of ten, zero regressions
in the selected checks, and a net saving in developer time across all ten.
No estimate of human time savings is possible without a timed human
comparison. Leave that dimension open if no such observations exist.

```mermaid
flowchart TD
  A[Pin sources, sampling rules and limits] --> B[Search a committed repository]
  A --> C[Define the comparison and record format]
  B --> D[Check against old cases and adversarial examples]
  C --> D
  D --> E[Freeze the candidate before selecting tasks]
  E --> F[Select two tickets per repository and seal their contracts]
  F --> G[Record all first attempts without solutions]
  G --> H[Reveal hints in stages]
  G --> I[Validate the parent and upstream controls]
  H --> J[Score checks, scope and interventions]
  I --> J
  J --> K[Repair a shared failure mode on development data]
  K --> L[Verify transfer, run regression checks and publish]
```

## A–D · Build the instrument

The starting revision recorded a supervised editor and the limits of
its evidence. Keep the existing
editor operations unchanged through the pilot. Add opt-in repository
discovery, with the host transporting Git blobs from a pinned revision
and Rust interpreting the request and binding candidates. Show the
reader why a location is relevant even if the editor needs clarification.
A high search score alone must never justify an edit. Preserve the
explicit file interface and existing review boundary. Do not execute
repository programs during generation.

Use only earlier development cases and invented fixtures before the freeze.
Exercise collisions, irrelevant mentions, unsupported requests, stale
scope, malformed sources, negative examples and a second application.
Measure discovery separately from the ability to edit. Store the candidate
revision and exact inputs before reading any target implementation.

## E–F · Select once

At planning time none of the five repositories had an open GitHub issue.
Use **historical ticket reconstructions**. These can test transfer to
previously unscored changes. They cannot establish blind performance on
independently submitted future tickets. The operator author has worked
in these repositories before.

| Repository | Frozen upstream tip | Commits since the last window |
| --- | --- | ---: |
| ozmaos | `79a23f6c` | 0 |
| ozma-sdk | `cf589cb9` | 1 |
| ozma | `d224dc25` | 11 |
| ozmastudio | `834a5dec` | 0 |
| ozagia | `bf25ddf6` | 0 |

Scan first parents newest first. Exclude merges and changes already
scored in the earlier reports (including the 25 subjects). Prefer changes
to one existing Python, JavaScript, Rust, workflow or requirements file
with up to 100 changed lines and separate executable checks. Choose
the first eligible change and then one in a different source file, to
sample different tasks. If a repository runs short, widen to two existing
files and 250 changed lines, then allow the same file. Record any further
exception. Exclude unrelated bundles, forbidden or live operations,
environment-only changes and tasks without a reproducible offline
behavior contract. Keep an exclusion log. Never replace a case because
a contestant fails. Classify familiarity after selection.

Use commit messages, the parent and, when needed, the changed tests
or public documentation to write the task. Record that exposure.
Name the behavior, relevant public interface and negative requirement.
Withhold internal locations, edit instructions and solutions from the
first prompt. Seal the tasks, allowed files and check plan before scoring.
Read the historical implementation only after recording first responses.

## G–J · Compare under one contract

* Use the exact Git parent for each contestant, one proposed patch, a
  ten-minute ceiling per task and no execution of the changed project
  before submission. No solution or test feedback on a first attempt.
  Record calls and elapsed times separately from setup, review and tests.
* Compare an overlap script with the frozen editor, Ocelot with discovery,
  and a direct coding pass by the current Codex session. The latter shares
  the task author's context and is a feasibility control. It cannot
  establish an independent head-to-head result. Keep its patches in
  disposable snapshots and retain hashes and reproducible evidence.
* Also give the script and editor the same bounded shortlist containing
  the target. Count retrieval separately. Preserve clarifications and
  wrong proposals. Then disclose the component, declaration, a concrete
  example and finally supported explicit instructions, cumulatively.
  Mark any impossible step and record what additional help was needed.
  No changing the operator library or dropping a failed task.
* Run the same pinned offline checks on parent, proposal and historical
  change. A pass needs a failing check fixed, existing behavior preserved,
  the requested effect and review constraints satisfied, and no unrelated
  edits. Distinguish an invalid control or setup failure from a failed
  assertion. Revert each separable edit where feasible and report which
  observations distinguish it. Count an empty patch as unresolved.
* Report all ten outcomes, rank of the relevant file, exact interventions,
  runtime, retained state and limitations. No cross-ticket memory or
  automated writes. No extrapolating from ten cases to a reliability rate.

## K–L · Use the failures

Choose a recurring missing capability, implement it in the Rust graph,
and rerun the affected tasks as **development** evidence. Reserve
additional examples or checks to challenge the improvement. Keep the
frozen results, including misses. Run the bounded coding suite and a
clean replay, update the guide and handoff, commit, merge and verify
the remote. The autonomous worker rollout is a separate decision.

## Development and transfer protocol

The ten initial responses are sealed at `09c563c6`. Their controls and
the guidance ladder are at `b4596632`. All ten initial Ocelot requests
needed clarification. Five partial instructions produced edits, none of
which fixed a failing check. A recurring gap was the inability to express
a sequence of statements while preserving existing code inside it.

The [first five plans](../evaluation/repository_coding/pilot/plans)
were written after seeing the solutions. They exercise that gap on two
SDK changes, two Ozagia changes and one Studio change. I chose these
cases for their fit to the new operations. All five passed the selected
checks during development. The other five cases remain open. The plans
supply implementation logic, so their results cannot count towards the
five first proposals in the decision above. Initial trials included
explicit file scopes for Studio and Ozagia. A duplicate `exercise`
required disambiguation. The runner activity change first matched two
list appends and needed the receiver narrowed to `rows`.

Before collecting further evidence, freeze the editor and the plans
together. Keep the following measures separate.

1. Replay the same ten ticket-only requests. For the five with plans,
   also run the exact instructions on the whole eligible parent. Check
   application to the expected path, a second run, the original tests
   and unchanged file hashes for the other inputs. Count instructor
   bytes, lessons and steps alongside the results.
2. Withdraw one editing step at a time, including a lesson definition
   only when its last use is removed. Keep the source selector. Record
   refusal, test failure, setup failure and unchanged tests separately.
   Add separate follow-up checks for unobserved effects.
3. Challenge all five unchanged plans on variants of their actual parents
   with operand names changed and the original checks intact. Also try
   a conflicting declaration and a missing required statement. Count a
   partial proposal as a failure on those negative cases. This measures
   transfer across source variations within five known tasks.
4. Separately look for real changes in additional revisions where two
   demonstration pairs can teach a third edit. Keep pilot and earlier
   scored changes out. Record the selection and every outcome, including
   the case where no suitable historical example exists. Do not use the
   third edit to choose the demonstration or tune a first proposal.

### Frozen transfer sample

At `36b05faf`, a block rule can infer renamed identifiers from two
worked examples. Can it produce an edit at a third real site? Freeze
that build before screening any groups. These are **edits to existing
statements**, a deliberately narrower question than ticket completion.

* Scan the five pinned first-parent histories in full, newest first,
  excluding merges, roots and previously evaluated commits. Use modified
  Python, JavaScript and Rust files, including tests. Exclude generated,
  dependency and vendored paths, non-text inputs, files over 4 MiB
  and large changes over 5,000 changed lines in these formats.
* Within each revision, group zero-context Git hunks by language and the
  removed lines after masking identifier-shaped words and normalising
  whitespace. Use 1–16 nonempty removed lines with a single leading
  indentation level after dedenting the first line. Pick the first
  three distinct old snippets in Git order per group. Give only the first
  two replacements to Rust. Require it to infer one rule and reproduce both
  examples exactly as isolated snippets. Do not inspect the third replacement
  to admit a rule. Preserve screening counts, including rejected groups.
* Take the first five admitted groups per repository, at most one per
  commit. Report exhaustion. Record all proposals before scoring. Try the
  third snippet and its original full file separately with `Adapt` and
  no position, count, file search or further teaching. A correct result
  reproduces the third replacement exactly. For a whole file require all
  bytes outside that one hunk to stay unchanged. Record withheld edits to
  other sites separately. This tests transfer to another edit in the same
  change. It supplies relevant examples and measures no runtime behavior.

## Execution record

| Steps | Checkpoint | Observed outcome |
| --- | --- | --- |
| A–E | `24a0de21`, `9da74ba9` | Froze search and the original operations after reproducing ten of eleven earlier changes from full eligible parents |
| F–G | `6fb266a7`, `09c563c6` | Sealed the ten contracts and initial responses before examining upstream implementations |
| H–J | `b4596632` | Ran parent, direct and historical checks, the guidance ladder, 57 hunk withdrawals and two supplemental probes |
| K | `ad598a26` through `37809fca` | Added statement examples, scoped file selection, signatures and carried bodies |
| K | `9722dae7`, `36b05faf`, `3d2f30e7` | Preserved two failures on renamed variants, fixed the declared dependencies and distinguished a missing continuity check |
| L | `1e3e8d73`, `f852f638` | Scored eight real third sites, all exact in isolation and zero exact in the whole file |
| L | `cf41eed6`, `cae8b245` | Added explicit binding choices and an indentation check. Seven assisted file edits were exact. The other parent was invalid Python |
| L | [Clean replay](../evaluation/reports/ocelot_coding_replay_20261226.json) | Repeated the original file cases, tickets, assisted transfers, five plans and five renamed variants. All selected candidate checks passed |
| L | `97a65483`, `ded77e80` | Checked the destination control flow and [removed 110 unused identifier records](../evaluation/reports/ocelot_coding_retention_20261226.json). Both checkpoint versions reproduced all five renamed patches |

The [handoff](ocelot-review-continuation-prompt.md) records integration
checks and the remaining questions. Keep the first response, the assisted
result and the historical control as separate observations.

## Follow-up · Can Ocelot derive prerequisites?

The checkpoint comparison left 797 bytes of step instructions and the
lesson handles for a repeat run. Starting at `45ede053`, keep the 18
lessons exactly as written. Give the editor the [terminal goals](../evaluation/repository_coding/pilot/goals.json),
declaration selectors and parameter extensions. Supply no ordered list
of intermediate edits. Freeze these requests before adding the planner.

```mermaid
flowchart LR
  M[Keep the examples and remove prerequisite steps] --> N[Derive obligations from declared inputs]
  N --> O[Check cycles, shared inputs and ambiguous scope]
  N --> P[Compare original and renamed files with explicit plans]
  O --> Q[Check omissions, reruns and costs]
  P --> Q
  Q --> R[Verify the integrated editor]
```

Count exact patch matches and stable second applications on the same
ten positive inputs. Reverse the lesson declarations to test sensitivity
to order. Keep the ten missing-statement and collision cases. Omit each
required producer in turn, including explicit parameter additions. A
partial proposal is an error. Measure bytes with and without the supplied
lessons. The historical checks apply only to identical candidate bytes
and pinned source versions. These are development cases. An instructor
has already specified the intended effects and dependencies.

At `d02e6bd0`, the [first schedule](../evaluation/reports/ocelot_coding_goals_first_20261226.json)
reproduced eight patches. On both verifier inputs, a step carried a loop
body before other steps changed its contents. The final operand comparison
refused both proposals. All ten producer omissions also stopped.

Try one schedule repair on the first failing body comparison. Only a
generated step may move, only inside its goal and only as far as its
first consumer. Keep all other operations in order. Do not retry changes
to ordinary identifiers or any other failed check. Rebuild from the
original source, require the same provisional output bytes in every file
and require all normal postconditions. Check the rule on new nested
examples as well as both failures.

**Result at `af5dd81d`.** The [repaired schedule](../evaluation/reports/ocelot_coding_goals_20261226.json)
reproduced all ten patches and the checked source hashes. Reversing
declarations changed no result. All 20 negative requests withheld the
patch. The [comparison](ocelot-coding-pilot.md#can-ocelot-plan-the-steps)
separates initial teaching cost from the cost of reuse.

For the verifier, the instructor asked for `prior` and `retain`.
Ocelot derived the other three operations. The dashed edge shows the
additional ordering found by replaying the failed check.

```mermaid
flowchart LR
  index --> associate --> classify --> prior
  index --> retain
  prior -. edit the body before preserving it .-> retain
```

## A subsequent window · Independent commit subjects

A fetch after the merge at `23c00e6c` found 19 additional first-parent
commits. The new tips are `2cbd663d` in ozma-sdk (14 commits since
`cf589cb9`) and `ef19787c` in ozma (five since `d224dc25`). Freeze this
window and editor here, before looking at the new subjects or diffs.
The other three upstream tips were unchanged. No further polling is
part of this trial.

1. Give each subject and the eligible parent snapshot to the merged editor.
   Save all 19 attempts, including empty results, plus the earlier word
   overlap control. Do not look at the changed paths until the predictions
   are saved. No test or target execution during this stage.
2. Score retrieval separately for modified eligible files, then for
   modified implementation files excluding tests. Show the cases where
   neither metric applies. Keep merges and documentation-only changes in
   the raw report. A title is a smaller input than a ticket.
3. Inspect titles, file names, original sources and changed tests. In
   each repository take the newest non-merge with a changed implementation
   in the supported languages and a separately runnable offline check
   that fails on its parent. Allow up to two existing implementation
   files. Record exclusions and exhaustion. For a coherent separable
   behavior use the check for that effect and name what remains outside it.
   Exclude unsafe, live, credentialed or externally mutating operations.
4. Try to instruct the frozen editor from that evidence, without reading
   the selected target implementation. Preserve the first proposed
   patch before testing it, then disclose feedback and count changes
   to the instructions. Run the same checks on the eventual historical
   control. No operator changes can count in this window.

Each later parent can contain an earlier solution. These are retrospective
trials on new arrivals, with complete isolation only between individual
editor requests. The instructor's help and results remain separate from
the initial ten-ticket trial.

### Arrival controls and additional probes

The newest SDK commit had a separable cache traffic suite. The newest
Ozma commit, `ef19787c`, tested a new script. No changed check directly
exercised the existing workflow. The next commit, `ffdf465e`, had a
changed transcript checker and synthetic unit tests. The [contracts](../evaluation/repository_coding/pilot/arrival_checks.py)
exclude device behavior and the rest of each commit. The editor proposed
one patch for each on the first instruction. Both were sealed at
`5865dd47` before execution. The parent copies failed 15 and one test,
respectively. The two candidates passed the selected 30 and nine tests.

Freeze two [additional probes](../evaluation/repository_coding/pilot/arrival_probes.py)
after the candidate checks and before opening either upstream implementation.
Check byte counters from independent observed reads, including cache
clears and evictions, for five quotas and 100 reads per quota. Make 1,042
single-number changes to the passing playback transcript. Compare the
existing candidate and historical programs on exactly those inputs.
A disagreement by itself does not identify the correct answer.

### Development after the arrival trial

The [first 500 cache readings](../evaluation/reports/ocelot_coding_arrivals_probes_20261226.json)
agreed with both programs. The transcript checkers disagreed on 26
inputs despite passing both selected suites. At `d14bbeda` the historical
implementation and the separate Kotlin producer have been inspected.
Keep every subsequent change in the development group.

```mermaid
flowchart TD
  U[Retain misses and identify missing observations] --> V[Infer a numeric condition from labeled rows]
  U --> W[Remove indentation added to empty lines]
  V --> X[Require a unique boundary and separate checks]
  X --> Y[Retry the supplied plans and the 1042 variations]
  W --> Y
  Y --> Z[Test joint changes and rerun the older cases]
```

Use a general class of integer conditions over one to four operands.
It includes upper and lower bounds, ordered differences and the spread
of a set of readings. A label of 1 means accept, 0 reject. If more
than one condition or bound fits, return a distinguishing observation
when available. Separate checks can reject the sole rule and cannot
select one. Bind the condition through the ordinary before and after
patterns and recheck it on the final source.

Replay the same two cases and keep the visible timing rules, training
rows and checks distinct. Also compare the two playback programs on 512
new transcripts. Use Python Random with seed 230026. Independently vary
the pause position, held position, return time, saved and restored
position together, seek position, playback position and first resumed
frame. Generate values near their limits as well as within them. Freeze
the exact inputs before checking the revised plans. This measures
agreement with a known reference and includes no new blind tickets.

The [512 combined inputs](../evaluation/repository_coding/pilot/joint.py) were fixed at a concatenated SHA-256 of
`dc83f3e0fc77aa69c20db9fdcdcb061fa0ccf498c9f42a9e226a18a38ce13240`.

### Follow-up results

| Steps | Evidence | Outcome |
| --- | --- | --- |
| M–R | `23c00e6c` | Recovered all ten assisted outputs from the goals, including both repaired orders |
| Subject window | `eb151311`, `5865dd47`, `fdb551cd` | Saved 19 clarification requests, two first instructed patches and all 26 single-input disagreements |
| U–W | `e0c289b8`, `2f12d851`, `dc4c321c` | Removed stray indentation, froze the new inputs and implemented the bounded search |
| X | `01f863d0`, `6c1fcdef` | Withholding one boundary prompted a question at 800 and 650 ms. Reversing an independent check blocked the patch |
| Y–Z | [Comparison](../evaluation/reports/ocelot_coding_guard_repair_20261226.json), `66dbc189` | Matched the known reference on 1,042 single and 512 combined variations, up from 1,016 and 461. Both selected suites and all 500 cache readings passed |

The [report](ocelot-coding-pilot.md#what-happened-on-the-next-19-commits)
separates supervised instruction before and after seeing the reference.
The historical window was replayed from `fdb551cd` and the repair from
`66dbc189`. Only the local build hashes were excluded from the comparison.

## Development · The remaining five tickets

Start with the editor merged at `66dbc189`. The [direct control](../evaluation/repository_coding/pilot/direct.json)
and historical changes are already known. The purpose is to measure which
changes the editor can carry out with sufficient instruction and where
that instruction still has to contain the implementation. No result in
this section can alter the original zero of ten.

```mermaid
flowchart TD
  AA[Keep the other five original contracts] --> AB[Write plans and record existing editor attempts]
  AA --> AC[Set renamed inputs and negative cases]
  AB --> AD[Implement shared operations for demonstrated gaps]
  AC --> AE[Check original and perturbed inputs]
  AD --> AE
  AE --> AF[Compare before and after on the pinned checks]
  AF --> AG[Recheck earlier outputs and publish costs and failures]
```

Use the AppImage guest budget and document history, desktop edition
picker, disposable provider pagination fixture and Studio traversal
display. Work only on local archives. Prefer a single eligible source
per ticket when possible. Studio can create a status element at runtime
if that satisfies the existing contract. Explicitly record any change
of source scope. Keep all behavioral checks, including the original
failure and preservation counts. Run the existing editor on the first
plans before changing its operators. Retain those results.

Use ordinary lessons and goals, selecting by declarations on the eligible
parent repository. No path hardcoding in the editor, no general file
replacement, and no test edits. Report plan bytes and which logic came
from the instructor. Run each final plan on an input with a changed local
name or equivalent surrounding code. Verify that the variant starts with
the same observed behavior and that the changed source preserves the
variation. Test a duplicate file and a missing anchor separately, requiring
a refusal with no partial patch. Check a second application. Rerun the
earlier cases and keep all development numbers separate from the unaided
and pre-reference results.

### Coverage results

The [initial responses](../evaluation/reports/ocelot_coding_remaining_first_20261226.json)
at `3972863b` proposed the traversal change on both source versions.
At `3fdf5873` and `9c782e5a` the editor gained exact multiline input
matching and more precise scope checks. At `4b226a66` three instructor
plans changed. The [comparison](ocelot-coding-pilot.md#how-much-did-the-editor-contribute-on-the-other-five-tickets)
replayed all four combinations on both source versions. All five final
plans passed the pinned checks. Studio's unchanged HTML was included in
the source hashes. All ten negative tests stopped before release.
The merge at `085db9a6` includes the [replay driver](../evaluation/repository_coding/pilot/remaining.py).

## Reusing a complete instruction

At `fac2dff5` reuse takes 55 lesson IDs plus 1,868 bytes of step
instructions across the two groups when using goals for the original
five. Test whether one explicit prior request ID per case can recover
that plan without copying old source bindings, a prior test outcome or
write permission. Scope this to the existing world adapter and explicit
source snapshots. Do not choose a task or apply a patch automatically.

```mermaid
flowchart LR
  BA[Bind the original instructions to a proposed change] --> BB[Resolve one explicit handle]
  BB --> BC[Plan from fresh source and record separate evidence]
  BC --> BD[Save and load all ten examples]
  BD --> BE[Compare renamed results, refusals and checkpoint growth]
```

Only offer whole-request reuse for a nonempty proposal where every
lesson made a checked edit. An already satisfied demonstration alone
is insufficient. Verify the original declarations, instruction order
and provenance. Refuse changed or incomplete references. After restart
compare the old and new interfaces on identical renamed sources, record
the cost of the stored evidence and try all ten missing anchors. Reuse
no stored source text and carry no behavioral assessment to another
proposal. Preserve the original lesson-ID interface and document what
happens to old checkpoints.

### Reuse results

The protocol was recorded at `be3b854b`. At `23bc576b` the native editor
began recording the full instruction digest and lesson count on qualifying
proposals. The world adapter resolves a request to the original instructions
and asks the editor to plan again. The [trial](../evaluation/repository_coding/pilot/reuse.py)
at `e77e73ae` and [report](../evaluation/reports/ocelot_coding_reuse_20261226.json)
at `d71b6e91` were merged at `71a18da8`.

Both methods reproduced all ten renamed patches from a restored world.
One request ID per plan was sufficient. All ten changed anchors stopped
the replay. The [cost comparison](ocelot-coding-pilot.md#reusing-a-complete-request)
includes newly recorded behavior observations for each preview. In a
separate migration check, five requests saved at `3972863b` lacked the
new record and were refused. Reusing the saved lesson IDs and steps once
gave five new request IDs that each replayed successfully.
