# What information does Ocelot need on a new change?

27 December 2026. Two repositories advanced again. We saw the tips,
counts and absence of merges before designing this experiment. We
have yet to open the new subjects, file names, patches or tests.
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
