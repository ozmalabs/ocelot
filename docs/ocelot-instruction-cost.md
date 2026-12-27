# What information does Ocelot need on a new change?

27 December 2026. Two repositories advanced again. We saw the tips,
counts and absence of merges before designing this experiment. At
that point we had yet to open the new subjects, paths, patches or tests.
Use the [previous survey](ocelot-fresh-siblings.md#freeze-and-order)
and [the eight first answers](ocelot-other-files.md#first-answers)
as separate comparisons. Do not reopen or regrade them.

## Plan

[SWE-RPG](https://arxiv.org/abs/2608.09072) separates recovering the
requirements and making a plan from producing an executable patch.
[SWE-Together](https://arxiv.org/abs/2606.29957) studies requests
that evolve during actual coding sessions. In this local experiment
a Git subject is a weak starting instruction. Measure what information
the editor still needs, how much arrives through follow-up instructions,
and what the resulting code does. A historical replay cannot measure
how long a developer would take.

| Project | Exclusive start | Inclusive end | Changes |
| --- | --- | --- | ---: |
| SDK | `1b7fbe3f` | `7421a910` | 40 |
| Studio | `d95aa38a` | `ad76155c` | 1 |

OzmaOS, Ozma and Ozagia had no further commits on the remote main
branch. Freeze the editor at `1bf45bf5422f27e6dd9ebf1d85bfb59b75e3867a`.
The local binary has SHA-256
`6e95ad76952ff04ed8eb4d68234afb7f867cbec45ad1b3697c035e23ea93b663`.

```mermaid
flowchart TD
  A[Freeze ranges and editor] --> B[Seal 41 subject-only answers]
  B --> C[Measure lead ranks and inspect changed file names]
  C --> D[Select small changes with separate tests]
  D --> E[Try a request from the parent and requirements]
  E --> F[Open reference and identify missing information]
  F --> G[Develop and test a reusable operation]
  G --> H[Repeat earlier checks and measure the cost of guidance]
```

1. Reuse the [collection](../evaluation/repository_coding/transfer/updates.py)
   and [review](../evaluation/repository_coding/transfer/update_review.py)
   with the next ranges. Use one empty session per ordinary subject,
   the parent corpus, the existing exclusions and a 300-second limit.
   Retain exclusions and failures. Seal answer digests before inspecting
   the files changed. Count any affected parent path and any affected
   production path at ranks one and ten. Check any proposed patch.
2. Keep the previous deterministic selection. For each project take
   its newest eligible change with one or two modified production files,
   up to 64 added and removed lines combined and at least one changed
   test or conformance file. Report empty selections. Keep work outside
   this subset separate. Only pursue ordinary coding tasks.
3. Before inspecting the selected production changes, use the subject,
   parent, and relevant checks or public requirements to write one
   request per eligible task. Limit extra text to 1,024 UTF-8 bytes.
   Do not supply the edited file or future implementation. Log what
   the instructions specify, any unavailable checks, partial proposals
   and unanswered questions. Commit these records before opening the
   production changes. The request writer is also the developer here.
4. Separate any subsequent development from the first requests. Identify
   which requirements the checks support. Compare how much assistance
   is necessary to produce a working edit, which parts were supplied
   explicitly and how much changed in production. Apply real proposals
   and test previous behavior as well as the new paths. Count a full
   commit only if the editor supplied all changed files.

## First requests

All [41 answers](../evaluation/reports/ocelot_transfer_20261227/latest/answers.json)
asked for clarification. The [review](../evaluation/reports/ocelot_transfer_20261227/latest/review.json)
counted only paths present in the parent corpus. The two columns
headed first and ten count tasks with a match at rank one and among
the first ten, respectively.

| Project | Subjects | Changed path present | First | Ten | Production present | First | Ten |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SDK | 40 | 26 | 9 | 22 | 12 | 7 | 12 |
| Studio | 1 | 1 | 1 | 1 | 1 | 1 | 1 |

The two selected production paths ranked second and first. We used
the new checks, the SDK prose requirements, and parent code to write
the two requests. The [frozen editor](../evaluation/reports/ocelot_transfer_20261227/latest/first.json)
could not carry out either instruction. Neither requested operation
existed. Counts include the final newline of each instruction file.

| Project | Change | Parent files | Subject bytes | Extra bytes | Production lines added plus removed |
| --- | --- | ---: | ---: | ---: | ---: |
| SDK | `ef3d2f16` | 1,044 | 76 | 500 | 51 |
| Studio | `ad76155c` | 138 | 69 | 75 | 15 |

The [Studio instruction](../evaluation/repository_coding/transfer/studio-owner.txt)
supplies the state, canvas and field name. It asks the first pointer
to keep control and requests cancellation on lost capture. The parent
has a second canvas with its own gesture handlers. Check moves,
release, cancellation and real loss of capture on the primary canvas.
Also try a second pointer down during a drag. The
[Pointer Events specification](https://www.w3.org/TR/pointerevents3/#dom-pointerevent-pointerid)
defines the identifier over active pointers. [Loss of capture](https://www.w3.org/TR/pointerevents3/#the-lostpointercapture-event)
can follow an ordinary release. A late event must leave a committed
edit alone.

The [SDK instruction](../evaluation/repository_coding/transfer/sdk-limits.txt)
names a new method, shared worker, two limits, error texts, an existing
slot check and a requirement to use local blocks. It points at the
existing inspection call and gives one-based positions for its
limit and result. It also selects a guarded branch reader in another
method and the size and height arguments to its block read. The
request writer has supplied a substantial part of the design. Check
the published append costs against actual success, insufficient
limits, state after a refusal and previous append behavior.

We will defer inspection of reference production code further, until
both proposed edits and test observations are recorded. The editor
developer has seen the selected parent code and new checks. This
measures guided development using those requirements.

## First proposals during development

We postponed opening the implementations and developed both operations
against the parent files and requirements. With the instructions
unchanged, `f3d9a1d1` proposed both edits. The [proposal
digests](../evaluation/reports/ocelot_transfer_20261227/latest/proposals.json)
are in `986078d8`. The two programs were designed with these tasks in
mind. Do not count them as two successes in the subject survey.

| Proposal | Supplied bytes | After file selection | Added bytes | Added lines | Removed lines |
| --- | ---: | ---: | ---: | ---: | ---: |
| SDK | 500 | 516 | 2,254 | 40 | 5 |
| Studio | 75 | 91 | 341 | 6 | 3 |

The middle column counts the scheduled instructions including a file
selection directive, with no final newline. The editor discovered both
files without a path in the request. Added bytes include indentation
and line endings, excluding diff markers. Generating more bytes than
the request does not establish a saving in developer time. The editor
needed new operations and the request writer had already studied the
code and tests.

The SDK proposal keeps the existing public signature, shares a worker
between the two methods, charges strict inspection at its actual cost
and guards two reads in the tail. The model reader comes from a
different operation. A [renamed thumbnail example](../runners/coding/tests/fixtures/thumbnails.py)
puts the level first and the size last, uses a different callback and
returns its cost in position two. In the [executable
test](../tests/test_repository_bounded.py) the original reader and
ordinary entry point still work. Eight more checks exercise the new
interface. This is a constructed transfer test.

The Studio proposal records the pointer at the original capture and
blocks a second start. Moves, release and cancellation require the
recorded identifier. It shares the existing cancellation handler with
loss of capture. [A palette example](../runners/coding/tests/pointer.rs)
also combines this instruction with field restoration in both orders.

## Checks before seeing the implementations

Both [first proposals](../evaluation/reports/ocelot_transfer_20261227/latest/checks.json)
applied to their parents. Repeating the instruction in each resulting
tree returned `already_satisfied` without another patch. We checked
the proposed production files in isolation. Neither proposal supplied
the tests or the rest of the commit.

* SDK fixed six new cases and preserved eight layout tests. Seven of
  the [eight additional cases](../evaluation/repository_coding/transfer/append_cases.py)
  failed on the parent and passed on the proposal. The eighth checks
  the ordinary signature. Of 18 other historical tests, 17 passed on
  both. That gives 39 of 40 distinct tests on the proposal. The
  runner repeats the eight layout tests with each suite.
* The one exception, `AppendEstimates.test_boundaries_and_repeated_source`,
  failed on both with the standard 8 MiB file size limit. Running it
  separately with only the file size limit raised to 32 MiB passed on
  both. The normal verification limit is unchanged.
* Studio failed the desktop camera assertion on line 45 on the parent.
  The proposal passed all five Firefox checks using software WebGL,
  including desktop and mobile, and 145 Node tests with one skip.
  All six [additional observations](../evaluation/repository_coding/transfer/pointer_effects.mjs)
  passed. Removing just the guard on a second start still passed the
  five browser checks but caused a page error in the additional run.
* Two attempts at the combined replay timed out during navigation and
  an unrelated UI click while the migration suite was busy. We paused
  the two migration workers for the successful replay, then resumed
  them. The editor, assertions and browser timeouts stayed the same.

## After opening the production files

We first opened the two implementations after committing the checks
in `35aa28e6`. [Comparing on the same parents](../evaluation/reports/ocelot_transfer_20261227/latest/reference.json)
gave the same outcomes on all the checks described above, including
the one historical failure. Neither production file matched byte for
byte. The two references also included files outside the requests.

Studio combined the absent-state and pointer checks with optional
chaining and removed redundant checks inside the handlers. The
proposal checked both conditions explicitly and kept the existing
handler bodies. The tests establish behavior only on the exercised
interactions.

The SDK used a callback argument to the tail. The proposal passed the
two limits and created the callback inside the tail. Both deducted
the actual inspection cost and guarded each branch. The proposal
deducted every leaf read. The original walk reaches at most one leaf.

Five [later diagnostic comparisons](../evaluation/repository_coding/transfer/append_priority.py)
show why a green feature suite is insufficient. Only one agreed.
When several conditions failed, the proposal reported invalid limits
before a closed workspace or stale revision, and a duplicate slot
before an invalid layout. Both reported an invalid limit before a
duplicate. The supplied instruction also selected a message specific
to grouped appends. Reusing that message for other layouts is
misleading. Error priority and exact wording were absent from the
first six tests. Keep the five comparisons separate from the original
assessment.

## Corrected order and message

The [follow-up](../evaluation/reports/ocelot_transfer_20261227/latest/followup.json)
uses `99cf2c29`. The shared worker preserves the original checks up to
the inspection, checks limits and locality, and checks the binding slot
immediately before entering the writer. The optional `local_error`
parameter changes the message in the new check only. A missing pair
of limits selects the ordinary route. Passing `None` in a supplied
pair is still an error.

| SDK instructions | Added bytes of guidance | Original 40 cases at 8 MiB | Diagnostic matches |
| --- | ---: | ---: | ---: |
| First proposal | 500 | 39 | 1 of 5 |
| Same request after review | 500 | 39 | 4 of 5 |
| [Supply the new message](../evaluation/repository_coding/transfer/sdk-limits-message.txt) | 553 | 39 | 5 of 5 |

The isolated file size control still passed at 32 MiB in both later
runs. The five later checks reflect knowledge of the reference. Treat
them as regression tests. A second leaf in the thumbnail example now
checks that the first read consumes part of a shared byte allowance.
The reader also rejects conflicting imports, ambiguous storage
aliases, a changed slot argument and mismatched call signatures.
The check cannot prove the meaning of a caller-specified cost index
or rule out side effects in third-party methods.
